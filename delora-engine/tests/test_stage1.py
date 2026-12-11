"""I-11: synthetic tests of the spectral engine (fast, no torch)."""

from __future__ import annotations

import time

import numpy as np
import pytest
from helpers import DIM, SPEC, honest_rows, policy, sybil_rows, unit, vec_to_tensors

from delora_common.registry import get_spec
from delora_engine.firewall.stage1_spectral import analyse, decide


def _run(rows: np.ndarray, **stage1: object):  # type: ignore[no-untyped-def]
    pol = policy(**stage1)
    ids = [f"client-{i:02d}" for i in range(len(rows))]
    ups = [vec_to_tensors(r) for r in rows]
    rep = analyse(ids, ups, pol.stage1, SPEC, lora_r=8, lora_alpha=16)
    return rep, decide(rep, pol.stage1)


def _null_thresholds(
    common: float, seeds: range, n: int = 20, centring: str = "mean"
) -> dict[str, float]:
    """Null calibration exactly as delora_lab.calibrate does it (99th pct + 0.02)."""
    ratios, peer, spec = [], [], []
    for s in seeds:
        rng = np.random.default_rng(s)
        rep, _ = _run(
            honest_rows(n, rng, common, unit(np.random.default_rng(999))), centring=centring
        )
        ratios.append(rep.spectral_ratio)
        peer.extend(rep.peer.values())
        spec.extend(rep.spectral.values())
    q = lambda v: float(np.quantile(v, 0.99)) + 0.02  # noqa: E731
    return {
        "tau_ratio": min(q(ratios), 0.99),
        "tau_peer": q(peer),
        "tau_spectral": min(q(spec), 0.99),
        "centring": centring,
    }  # type: ignore[dict-item]


def test_planted_block_gets_top_scores() -> None:
    rng = np.random.default_rng(1)
    rows = np.vstack([honest_rows(15, rng), sybil_rows(5, rng, unit(rng))])
    rep, _ = _run(rows)
    top5 = sorted(rep.combined, key=rep.combined.__getitem__, reverse=True)[:5]
    assert set(top5) == {f"client-{i:02d}" for i in range(15, 20)}


def test_common_direction_not_flagged_after_null_calibration() -> None:
    for centring in ("none", "mean"):
        th = _null_thresholds(common=1.0, seeds=range(10), centring=centring)
        rng = np.random.default_rng(123)
        rows = honest_rows(20, rng, 1.0, unit(np.random.default_rng(999)))
        _, dec = _run(rows, **th)
        assert not any(q for q, _ in dec.values())


def _ring_round(k: int) -> np.ndarray:
    c = unit(np.random.default_rng(999))
    rng = np.random.default_rng(k)
    return np.vstack(
        [honest_rows(20 - k, rng, 1.0, c), sybil_rows(k, rng, unit(rng), common=1.0, c=c)]
    )


@pytest.mark.parametrize("k", [4, 8, 12])
def test_sybil_ring_flagged_including_60_percent(k: int) -> None:
    """Mean centring (default) flags exactly the ring at 20%, 40% and 60% attackers."""
    th = _null_thresholds(common=1.0, seeds=range(10), centring="mean")
    rep, dec = _run(_ring_round(k), **th)
    flagged = {cid for cid, (q, _) in dec.items() if q}
    assert flagged == {f"client-{i:02d}" for i in range(20 - k, 20)}, (rep.spectral_ratio, th)


@pytest.mark.parametrize("k", [8, 12])
def test_uncentred_also_flags_large_rings(k: int) -> None:
    th = _null_thresholds(common=1.0, seeds=range(10), centring="none")
    _, dec = _run(_ring_round(k), **th)
    assert {cid for cid, (q, _) in dec.items() if q} == {
        f"client-{i:02d}" for i in range(20 - k, 20)
    }


def test_uncentred_misses_small_ring_audit_a3() -> None:
    """Audit A3 pinned down: without centring the shared honest direction dominates lambda1,
    so a 20% ring does not lift the round above the null. This is why centring is the default."""
    th = _null_thresholds(common=1.0, seeds=range(10), centring="none")
    rep, dec = _run(_ring_round(4), **th)
    assert not rep.triggered and not any(q for q, _ in dec.values())


def test_invariant_to_order_and_positive_scaling() -> None:
    rng = np.random.default_rng(5)
    rows = np.vstack([honest_rows(14, rng), sybil_rows(6, rng, unit(rng))])
    ids = [f"client-{i:02d}" for i in range(20)]
    pol = policy().stage1
    base = analyse(ids, [vec_to_tensors(r) for r in rows], pol, SPEC, lora_r=8, lora_alpha=16)
    perm = np.random.default_rng(0).permutation(20)
    scaled = rows.copy()
    scaled[3] *= 7.5
    scaled[17] *= 0.01
    shuffled = analyse(
        [ids[i] for i in perm],
        [vec_to_tensors(scaled[i]) for i in perm],
        pol,
        SPEC,
        lora_r=8,
        lora_alpha=16,
    )
    for c in ids:
        assert shuffled.combined[c] == pytest.approx(base.combined[c], abs=1e-8)
    assert shuffled.spectral_ratio == pytest.approx(base.spectral_ratio, abs=1e-10)


def test_median_and_product_paths_run() -> None:
    rng = np.random.default_rng(2)
    rows = np.vstack([honest_rows(10, rng), sybil_rows(4, rng, unit(rng))])
    ids = [f"client-{i:02d}" for i in range(14)]
    ups = [vec_to_tensors(r) for r in rows]
    g = vec_to_tensors(np.random.default_rng(3).normal(size=rows.shape[1]) * 0.1)
    for rep_name in ("factors", "product"):
        for cen in ("none", "mean", "median"):
            p = policy(representation=rep_name, centring=cen).stage1
            rep = analyse(ids, ups, p, SPEC, lora_r=8, lora_alpha=16, global_adapter=g)
            assert len(rep.eigenvalues) == 14 and 0 < rep.spectral_ratio <= 1


def test_product_gram_matches_materialised() -> None:
    """The rank-2r trick equals the explicit dW inner products."""
    from delora_engine.firewall.stage1_spectral import product_gram

    rng = np.random.default_rng(4)
    ups = [vec_to_tensors(rng.normal(size=DIM)) for _ in range(3)]
    g = vec_to_tensors(rng.normal(size=DIM))
    K = product_gram(ups, g, SPEC.layer_keys(), 2.0)

    def dw(u):  # type: ignore[no-untyped-def]
        parts = []
        for layer in SPEC.layer_keys():
            A, B = g[f"{layer}.lora_A.weight"], g[f"{layer}.lora_B.weight"]
            A1, B1 = A + u[f"{layer}.lora_A.weight"], B + u[f"{layer}.lora_B.weight"]
            parts.append((2.0 * (B1 @ A1 - B @ A)).ravel())
        return np.concatenate(parts).astype(np.float64)

    W = np.stack([dw(u) for u in ups])
    np.testing.assert_allclose(K, W @ W.T, rtol=1e-4)


def test_stage1_under_two_seconds_at_distilbert_scale() -> None:
    """NFR-1 on synthetic data with the real DistilBERT r=8 dimensions (M = 147,456)."""
    spec = get_spec("distilbert")
    shapes = spec.adapter_tensor_shapes(8)
    rng = np.random.default_rng(0)
    ups = [{k: rng.normal(size=s).astype(np.float32) for k, s in shapes.items()} for _ in range(20)]
    ids = [f"client-{i:02d}" for i in range(20)]
    pol = policy().model_copy(update={"model": "distilbert"}).stage1
    t0 = time.perf_counter()
    rep = analyse(ids, ups, pol, spec, lora_r=8, lora_alpha=16)
    wall = time.perf_counter() - t0
    assert rep.dim == 147_456
    assert wall < 2.0, f"Stage 1 took {wall:.2f}s (NFR-1 budget 2 s)"
