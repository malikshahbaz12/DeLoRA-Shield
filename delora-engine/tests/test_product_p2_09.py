"""P2-09: factor-averaging error and the product-mean SVD aggregator (known answers)."""

from __future__ import annotations

import numpy as np
import pytest

from delora_engine.aggregation import RoundContext, aggregate_round
from delora_engine.aggregation.product import (
    factor_averaging_error,
    lora_layers,
    product_mean_svd,
)

L = "m.layer"


def _ad(A: np.ndarray, B: np.ndarray) -> dict[str, np.ndarray]:
    return {
        f"{L}.lora_A.weight": np.asarray(A, dtype=np.float32),
        f"{L}.lora_B.weight": np.asarray(B, dtype=np.float32),
    }


def test_factor_averaging_error_by_hand() -> None:
    # global A = 1, B = 0. Client 1: A = 2, B = 1 (product 2); client 2: A = 0, B = 3 (product 0).
    # mean product 1; product of means 2 * 1 = 2; error 1; change from BA = 0 is 1.
    g = _ad([[1.0]], [[0.0]])
    ups = [_ad([[1.0]], [[1.0]]), _ad([[-1.0]], [[3.0]])]
    res = factor_averaging_error(ups, g)
    assert res["rel_to_mean_product"] == pytest.approx(1.0)
    assert res["rel_to_mean_change"] == pytest.approx(1.0)
    assert res["layers"][L]["rel_to_mean_product"] == pytest.approx(1.0)


def test_one_client_has_no_averaging_error() -> None:
    rng = np.random.default_rng(0)
    g = _ad(rng.normal(size=(4, 9)), rng.normal(size=(7, 4)))
    up = _ad(rng.normal(size=(4, 9)), rng.normal(size=(7, 4)))
    assert factor_averaging_error([up, up], g)["rel_to_mean_product"] == pytest.approx(0, abs=1e-6)


def test_product_mean_svd_drops_what_rank_r_cannot_hold() -> None:
    # r = 1, global zero: client products E11 and E22, mean diag(0.5, 0.5): half the energy
    # (0.25 of 0.5) is beyond rank 1.
    g = _ad(np.zeros((1, 2)), np.zeros((2, 1)))
    ups = [_ad([[1.0, 0.0]], [[1.0], [0.0]]), _ad([[0.0, 1.0]], [[0.0], [1.0]])]
    out, dropped = product_mean_svd(ups, g)
    assert dropped == pytest.approx(0.5)
    W = out[f"{L}.lora_B.weight"].astype(np.float64) @ out[f"{L}.lora_A.weight"].astype(np.float64)
    assert np.linalg.matrix_rank(W) == 1 and np.linalg.norm(W) == pytest.approx(0.5)


def test_product_mean_svd_is_exact_when_the_mean_has_rank_r() -> None:
    rng = np.random.default_rng(1)
    g = _ad(rng.normal(size=(3, 10)), rng.normal(size=(8, 3)))
    # every client moves only B, so every product has the global A's row space: the mean has rank r
    ups = [_ad(np.zeros((3, 10)), rng.normal(size=(8, 3))) for _ in range(4)]
    out, dropped = product_mean_svd(ups, g)
    assert dropped == pytest.approx(0.0, abs=1e-12)
    a, b = f"{L}.lora_A.weight", f"{L}.lora_B.weight"
    new = (g[b] + out[b]).astype(np.float64) @ (g[a] + out[a]).astype(np.float64)
    mean = np.mean(
        [(g[b] + u[b]).astype(np.float64) @ (g[a] + u[a]).astype(np.float64) for u in ups], axis=0
    )
    np.testing.assert_allclose(new, mean, rtol=1e-4, atol=1e-5)


def test_aggregate_round_product_mean_svd() -> None:
    g = _ad(np.zeros((1, 2)), np.zeros((2, 1)))
    ups = [_ad([[1.0, 0.0]], [[1.0], [0.0]]), _ad([[0.0, 1.0]], [[0.0], [1.0]])]
    ctx = RoundContext(["a", "b"], global_adapter=g)
    _, w = aggregate_round("product_mean_svd", ups, ctx)
    assert w is None and ctx.info["dropped_energy"] == pytest.approx(0.5)
    with pytest.raises(ValueError, match="global adapter"):
        aggregate_round("product_mean_svd", ups, RoundContext(["a", "b"]))


def test_lora_layers_needs_pairs() -> None:
    assert lora_layers(["x.lora_A.weight", "x.lora_B.weight"]) == ["x"]
    with pytest.raises(ValueError):
        lora_layers(["x.lora_A.weight"])
