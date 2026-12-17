"""P2-02: seeded random sign projection of the client matrix.

The distortion test uses TinyLlama-size adapters (1,126,400 factor parameters at rank 8 on q and
v): 20 clients with a shared honest component, individual noise and a colluding group, so the
pairwise cosines span a range. Every pairwise cosine after sketching must stay within the
Johnson-Lindenstrauss bound derived in ``delora_engine.firewall.sketch`` (delta = 0.01).
"""

from __future__ import annotations

import math
import time

import numpy as np
import pytest
from helpers import policy
from pydantic import ValidationError

from delora_common.registry import get_spec
from delora_engine.firewall.sketch import BLOCK, cosine_bound, jl_epsilon, sketch
from delora_engine.firewall.stage1_spectral import analyse

TINYLLAMA_PARAMS = 1_126_400
N = 20
DELTA = 0.01


def _cos(X: np.ndarray) -> np.ndarray:
    Xn = X / np.linalg.norm(X, axis=1, keepdims=True)
    return Xn @ Xn.T


@pytest.fixture(scope="module")
def tinyllama_rows() -> np.ndarray:
    spec = get_spec("tinyllama")
    d = sum(int(np.prod(s)) for s in spec.adapter_tensor_shapes(8).values())
    assert d == TINYLLAMA_PARAMS
    rng = np.random.default_rng(7)
    shared = rng.normal(size=d)
    ring = rng.normal(size=d)
    rows = []
    for i in range(N):
        x = 0.5 * shared + rng.normal(size=d)
        if i >= 14:  # six colluding clients
            x += 2.0 * ring
        rows.append(x)
    return np.stack(rows)


def test_jl_bound_formula() -> None:
    eps = jl_epsilon(1024, N, DELTA)
    need = 2 * math.log(2 * N * N / DELTA) / 1024
    assert eps * eps / 2 - eps**3 / 3 == pytest.approx(need, rel=1e-9)
    assert jl_epsilon(4096, N, DELTA) < eps  # more dimensions, tighter bound
    assert jl_epsilon(8, N, DELTA) == 1.0 and cosine_bound(1.0) == math.inf
    assert cosine_bound(0.1) == pytest.approx(0.2 / 0.9)


@pytest.mark.parametrize(
    "k",
    [pytest.param(512, marks=pytest.mark.slow), 1024, pytest.param(2048, marks=pytest.mark.slow)],
)
def test_cosine_distortion_within_the_jl_bound(tinyllama_rows: np.ndarray, k: int) -> None:
    exact = _cos(tinyllama_rows)
    t0 = time.perf_counter()
    S = sketch(tinyllama_rows, k, seed=0)
    secs = time.perf_counter() - t0
    measured = float(np.abs(_cos(S) - exact).max())
    bound = cosine_bound(jl_epsilon(k, N, DELTA))
    print(f"k={k}: max |cos distortion| = {measured:.4f}, JL bound = {bound:.4f}, {secs:.2f} s")
    assert exact.min() < 0.3 and exact[14:, 14:].min() > 0.7  # a real spread of cosines
    assert measured <= bound
    # The worst case is loose: the typical error is about 1/sqrt(k), far below the bound.
    assert measured < 6 / math.sqrt(k)


def test_sketch_is_seeded_linear_and_row_independent() -> None:
    rng = np.random.default_rng(1)
    X = rng.normal(size=(5, 3 * BLOCK + 17))
    a = sketch(X, 64, seed=3)
    assert np.array_equal(a, sketch(X, 64, seed=3))
    assert not np.allclose(a, sketch(X, 64, seed=4))
    # float32 block products: equal up to float32 rounding, not bit for bit across batch sizes
    tol = {"rtol": 1e-4, "atol": 1e-4 * float(np.abs(a).max())}
    assert np.allclose(sketch(X[2:3], 64, seed=3), a[2:3], **tol)  # rows are independent
    assert np.allclose(sketch(2 * X[:2] - X[2:4], 64, seed=3), 2 * a[:2] - a[2:4], **tol)
    # unbiased squared norm: E||Sx||^2 = ||x||^2
    big = sketch(X, 4096, seed=0)
    ratio = (np.linalg.norm(big, axis=1) / np.linalg.norm(X, axis=1)) ** 2
    assert np.all(np.abs(ratio - 1) < 0.15)


def _ups(seed: int = 0) -> tuple[list[str], list[dict[str, np.ndarray]]]:
    spec = get_spec("distilbert")
    shapes = spec.adapter_tensor_shapes(8)
    rng = np.random.default_rng(seed)
    ring = {k: rng.normal(size=s) for k, s in shapes.items()}
    ups = []
    for i in range(12):
        u = {k: 0.01 * rng.normal(size=s) for k, s in shapes.items()}
        if i >= 8:
            u = {k: v + 0.03 * ring[k] for k, v in u.items()}
        ups.append({k: v.astype(np.float32) for k, v in u.items()})
    return [f"c{i:02d}" for i in range(12)], ups


def test_analyse_with_sketch_tracks_the_exact_report() -> None:
    ids, ups = _ups()
    spec = get_spec("distilbert")
    exact_pol = policy().model_copy(update={"model": "distilbert"}).stage1
    sk_pol = exact_pol.model_copy(update={"sketch_dim": 2048, "sketch_seed": 0})
    ex = analyse(ids, ups, exact_pol, spec, lora_r=8, lora_alpha=16)
    sk = analyse(ids, ups, sk_pol, spec, lora_r=8, lora_alpha=16)
    assert sk.dim == 2048 and sk.sketch == {"dim": 2048, "seed": 0}
    assert sk.memory_bytes == 12 * 2048 * 8 < ex.memory_bytes
    assert abs(sk.spectral_ratio - ex.spectral_ratio) < 0.05
    assert sk.triggered == ex.triggered
    top_ex = sorted(ex.peer, key=ex.peer.__getitem__)[-4:]
    top_sk = sorted(sk.peer, key=sk.peer.__getitem__)[-4:]
    assert set(top_ex) == set(top_sk) == {"c08", "c09", "c10", "c11"}
    assert "sketch" in sk.to_dict() and "sketch" in sk.round_evidence()
    assert "sketch" not in ex.to_dict() and "sketch" not in ex.round_evidence()


def test_policy_refuses_nonlinear_steps_with_a_sketch() -> None:
    s1 = policy().stage1
    with pytest.raises(ValidationError, match="median"):
        type(s1).model_validate({**s1.model_dump(), "sketch_dim": 256, "centring": "median"})
    with pytest.raises(ValidationError, match="factors"):
        type(s1).model_validate({**s1.model_dump(), "sketch_dim": 256, "representation": "product"})
    with pytest.raises(ValidationError):
        type(s1).model_validate({**s1.model_dump(), "sketch_dim": 8})  # below 16


def test_exact_stays_the_default_and_the_hash_is_unchanged() -> None:
    from pathlib import Path

    from delora_common.policy import load_policy, policy_hash

    root = Path(__file__).resolve().parents[2] / "policies"
    pol = load_policy(root / "default.yaml")
    assert pol.stage1.sketch_dim is None
    assert policy_hash(pol).startswith("fda67628900d")
    with_sketch = pol.with_stage1(sketch_dim=1024)
    assert policy_hash(with_sketch) != policy_hash(pol)
