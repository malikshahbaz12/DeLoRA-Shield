"""P2-01: the factor-space Gram and per-client singular values match the dense products.

Ranks 1, 4, 8 and 16; DistilBERT-size (768 x 768) and TinyLlama v_proj-size (256 x 2048) layers;
several seeds; and a rank-deficient update. The dense path (materialised dW) is the reference.
The median-centred Gram must still materialise dW; its threaded form must be bit-identical to the
plain single-threaded ``np.median`` computation it replaced.
"""

from __future__ import annotations

import numpy as np
import pytest

from delora_engine.firewall.stage1_spectral import (
    _median_rows,
    _product_factors,
    product_gram,
    product_gram_dense,
    product_median_centred_gram,
    product_singular_values,
)

SHAPES = {"q": (768, 768), "v_tiny": (256, 2048)}


def _adapter(rng: np.random.Generator, r: int, shapes: dict[str, tuple[int, int]], s: float = 1.0):
    a: dict[str, np.ndarray] = {}
    for name, (out_dim, in_dim) in shapes.items():
        a[f"{name}.lora_A.weight"] = (rng.standard_normal((r, in_dim)) * s).astype(np.float32)
        a[f"{name}.lora_B.weight"] = (rng.standard_normal((out_dim, r)) * s).astype(np.float32)
    return a


@pytest.mark.parametrize("r", [1, 4, 8, 16])
@pytest.mark.parametrize("seed", [0, 1])
def test_gram_matches_dense(r: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    g = _adapter(rng, r, SHAPES, 0.05)
    ups = [_adapter(rng, r, SHAPES, 0.01) for _ in range(5)]
    K = product_gram(ups, g, list(SHAPES), 2.0)
    D = product_gram_dense(ups, g, list(SHAPES), 2.0)
    np.testing.assert_allclose(K, D, rtol=1e-9, atol=1e-12 * np.abs(D).max())
    assert np.array_equal(K, K.T)


@pytest.mark.parametrize("r", [1, 4, 8, 16])
@pytest.mark.parametrize("layer", list(SHAPES))
def test_singular_values_match_dense_svd(r: int, layer: str) -> None:
    rng = np.random.default_rng(r)
    g = _adapter(rng, r, SHAPES, 0.05)
    u = _adapter(rng, r, SHAPES, 0.01)
    sv = product_singular_values(u, g, [layer], 2.0)[layer]
    P, Q = _product_factors(u, g, layer, 2.0)
    dense = np.linalg.svd(P @ Q, compute_uv=False)[: 2 * r]
    assert sv.shape == (2 * r,)
    np.testing.assert_allclose(sv, dense, rtol=1e-8, atol=1e-10 * dense[0])


def test_rank_deficient_update() -> None:
    """An update that only changes A along one direction: dW has rank 1, the rest are ~0."""
    rng = np.random.default_rng(3)
    r = 8
    g = _adapter(rng, r, {"q": (768, 768)}, 0.05)
    u = {k: np.zeros_like(v) for k, v in g.items()}
    u["q.lora_A.weight"][0] = rng.standard_normal(768).astype(np.float32) * 0.01
    sv = product_singular_values(u, g, ["q"], 2.0)["q"]
    P, Q = _product_factors(u, g, "q", 2.0)
    dense = np.linalg.svd(P @ Q, compute_uv=False)[: 2 * r]
    np.testing.assert_allclose(sv, dense, atol=1e-9 * dense[0])
    assert sv[0] > 0 and np.all(sv[1:] < 1e-6 * sv[0])
    K = product_gram([u, u], g, ["q"], 2.0)
    np.testing.assert_allclose(K, product_gram_dense([u, u], g, ["q"], 2.0), rtol=1e-9)


def _median_centred_reference(ups, g, layers, scale, norms):  # type: ignore[no-untyped-def]
    """The pre-P2-01 implementation, verbatim apart from its name."""
    K = np.zeros((len(ups), len(ups)))
    for layer in layers:
        W = np.stack(
            [(P @ Q).ravel() for P, Q in (_product_factors(u, g, layer, scale) for u in ups)]
        )
        W = W / norms[:, None]
        W -= np.median(W, axis=0, keepdims=True)
        K += W @ W.T
    return K


@pytest.mark.parametrize("n", [1, 2, 5, 20])
def test_median_centred_gram_bit_identical_to_reference(n: int) -> None:
    rng = np.random.default_rng(n)
    g = _adapter(rng, 4, SHAPES, 0.05)
    ups = [_adapter(rng, 4, SHAPES, 0.01) for _ in range(n)]
    norms = np.sqrt(np.diag(product_gram(ups, g, list(SHAPES), 2.0)))
    K, peak = product_median_centred_gram(ups, g, list(SHAPES), 2.0, norms)
    assert np.array_equal(K, _median_centred_reference(ups, g, list(SHAPES), 2.0, norms))
    largest = max(o * i for o, i in SHAPES.values())
    assert peak == 2 * n * largest * 8  # two reused buffers of the largest layer


@pytest.mark.parametrize("shape", [(1, 7), (4, 1), (20, 10_001), (21, 3_333)])
def test_median_rows_bit_identical_to_numpy(shape: tuple[int, int]) -> None:
    W = np.random.default_rng(0).standard_normal(shape)
    W[:, ::7] = 0.5  # ties
    assert np.array_equal(_median_rows(W), np.median(W, axis=0))


@pytest.mark.parametrize("centring", ["none", "mean"])
def test_product_path_meets_nfr1_at_distilbert_scale(centring: str) -> None:
    """NFR-1 for the product representation on the factor path (20 clients, DistilBERT r=8).

    product/median still forms every dW; its time is reported from the E-4 run (RESULTS.md, P2-01
    section) rather than asserted here, because 1.9 s on the laptop leaves no CI margin.
    """
    import time

    from helpers import policy

    from delora_common.registry import get_spec
    from delora_engine.firewall.stage1_spectral import analyse

    spec = get_spec("distilbert")
    shapes = spec.adapter_tensor_shapes(8)
    rng = np.random.default_rng(0)
    g = {k: (0.05 * rng.normal(size=s)).astype(np.float32) for k, s in shapes.items()}
    ups = [
        {k: (0.01 * rng.normal(size=s)).astype(np.float32) for k, s in shapes.items()}
        for _ in range(20)
    ]
    pol = policy(representation="product", centring=centring).model_copy(
        update={"model": "distilbert"}
    )
    t0 = time.perf_counter()
    rep = analyse(
        [f"c{i:02d}" for i in range(20)],
        ups,
        pol.stage1,
        spec,
        lora_r=8,
        lora_alpha=16,
        global_adapter=g,
    )
    wall = time.perf_counter() - t0
    assert rep.memory_bytes == 20 * 20 * 8  # only the n x n Gram; no dW is formed
    assert wall < 2.0, f"Stage 1 took {wall:.2f}s (NFR-1 budget 2 s)"
