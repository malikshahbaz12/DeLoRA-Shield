"""P2-08 known-answer tests: Multi-Krum, FoolsGold, FLTrust and aggregate_round."""

from __future__ import annotations

import math

import numpy as np
import pytest

from delora_engine.aggregation import (
    FoolsGold,
    RoundContext,
    aggregate_round,
    default_krum_f,
    fltrust,
    multi_krum,
    root_update_from_references,
)
from delora_engine.aggregation.baselines import foolsgold_weights, krum_scores


def _u(*v: float) -> dict[str, np.ndarray]:
    return {"w": np.asarray(v, dtype=np.float32)}


# ------------------------------------------------------------------ Multi-Krum


def test_krum_scores_by_hand() -> None:
    # points 0, 1, 2, 10, 11 with f = 1: each score sums the n - f - 2 = 2 nearest squared distances
    X = np.array([[0.0], [1.0], [2.0], [10.0], [11.0]])
    np.testing.assert_allclose(krum_scores(X, 1), [1 + 4, 1 + 1, 1 + 4, 1 + 64, 1 + 81])


@pytest.mark.parametrize(("m", "expected"), [(1, 1.0), (3, 1.0), (4, 13 / 4), (None, 13 / 4)])
def test_multi_krum_selects_and_averages(m: int | None, expected: float) -> None:
    ups = [_u(x) for x in (0.0, 1.0, 2.0, 10.0, 11.0)]
    out, w = multi_krum(ups, f=1, m=m)  # m=None -> n - f = 4
    assert float(out["w"][0]) == pytest.approx(expected)
    assert int(w.sum()) == (4 if m is None else m)
    assert w[4] == 0.0  # the farthest point is never selected


def test_default_krum_f_respects_blanchard_condition() -> None:
    for n in range(3, 40):
        f = default_krum_f(n)
        assert 2 * f + 2 < n and (n < 5 or 2 * (f + 1) + 2 >= n)
    assert default_krum_f(20) == 8
    with pytest.raises(ValueError):
        krum_scores(np.zeros((4, 1)), 2)


# ------------------------------------------------------------------ FoolsGold


def test_foolsgold_weights_by_hand() -> None:
    # a, b at cosine 0.5, c orthogonal: alpha = [0.5, 0.5, 1] -> c is 0.99 -> logit -> 1;
    # a and b: ln(0.5 / 0.5) + 0.5 = 0.5
    H = np.array([[1.0, 0.0, 0.0], [0.5, math.sqrt(3) / 2, 0.0], [0.0, 0.0, 1.0]])
    np.testing.assert_allclose(foolsgold_weights(H), [0.5, 0.5, 1.0])


def test_identical_sybils_get_zero_weight() -> None:
    honest = [_u(*row) for row in np.eye(6)[:3]]
    sybil = _u(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
    ups = [*honest, sybil, sybil, sybil]
    out, w = FoolsGold()(ups, [f"c{i}" for i in range(6)])
    np.testing.assert_allclose(w, [1, 1, 1, 0, 0, 0])
    np.testing.assert_allclose(out["w"], [1 / 3, 1 / 3, 1 / 3, 0, 0, 0], rtol=1e-6)


def test_foolsgold_history_is_keyed_by_client_id() -> None:
    e = np.eye(5)
    fg = FoolsGold()
    fg([_u(*e[0]), _u(*e[0]), _u(*e[1])], ["c1", "c2", "c3"])  # c1 and c2 identical in round 1
    _, w = fg([_u(*e[2]), _u(*e[3]), _u(*e[4])], ["c1", "c2", "c3"])
    # histories e0+e2, e0+e3, e1+e4: c1 and c2 at cosine 0.5 -> 0.5 each; c3 -> 1
    np.testing.assert_allclose(w, [0.5, 0.5, 1.0])
    _, fresh = FoolsGold()([_u(*e[2]), _u(*e[3]), _u(*e[4])], ["c1", "c2", "c3"])
    np.testing.assert_allclose(fresh, [1.0, 1.0, 1.0])
    # order of the clients does not matter, the id does
    fg2 = FoolsGold()
    fg2([_u(*e[0]), _u(*e[0]), _u(*e[1])], ["c1", "c2", "c3"])
    _, w2 = fg2([_u(*e[4]), _u(*e[2]), _u(*e[3])], ["c3", "c1", "c2"])
    np.testing.assert_allclose(w2, [1.0, 0.5, 0.5])


def test_foolsgold_all_identical_gives_a_zero_update() -> None:
    out, w = FoolsGold()([_u(1.0, 2.0)] * 3, ["a", "b", "c"])
    assert not w.any() and not out["w"].any()


# ------------------------------------------------------------------ FLTrust


def test_fltrust_by_hand() -> None:
    # g0 = (2, 0): x1 = (3, 0) trust 1 -> (2, 0); x2 = (0, 5) trust 0; x3 = (1, 1) trust 1/sqrt2
    # -> (sqrt2, sqrt2); x4 = (-1, 0) trust 0. Aggregate = (2 + 1, 1) / (1 + 1/sqrt2).
    ups = [_u(3, 0), _u(0, 5), _u(1, 1), _u(-1, 0)]
    out, ts = fltrust(ups, root_update=_u(2, 0))
    s = 1 / math.sqrt(2)
    np.testing.assert_allclose(ts, [1, 0, s, 0], atol=1e-12)
    np.testing.assert_allclose(out["w"], [3 / (1 + s), 1 / (1 + s)], rtol=1e-6)


def test_fltrust_no_trust_gives_a_zero_update() -> None:
    out, ts = fltrust([_u(-1, 0), _u(0, 1)], root_update=_u(1, 0))
    assert not ts.any() and not out["w"].any()


def test_root_update_is_the_mean_of_every_reference() -> None:
    refs = {0: [_u(1, 0), _u(3, 0)], 1: [_u(0, 4), _u(0, 0)]}
    np.testing.assert_allclose(root_update_from_references(refs)["w"], [1.0, 1.0])


# ------------------------------------------------------------------ aggregate_round


def test_aggregate_round_dispatch() -> None:
    ups = [_u(x) for x in (0.0, 1.0, 2.0, 10.0, 11.0)]
    ids = ["a", "b", "c", "d", "e"]
    out, w = aggregate_round("fedavg", ups, RoundContext(ids))
    assert w is None and float(out["w"][0]) == pytest.approx(4.8)
    out, w = aggregate_round("krum", ups, RoundContext(ids, krum_f=1))
    assert w == {"a": 1.0, "b": 1.0, "c": 1.0, "d": 1.0, "e": 0.0}
    with pytest.raises(ValueError, match="server update"):
        aggregate_round("fltrust", ups, RoundContext(ids))
    out, w = aggregate_round("fltrust", ups, RoundContext(ids, root_update=_u(1.0)))
    assert w is not None and w["a"] == 0.0 and w["b"] == 1.0  # the zero update gets no trust
    with pytest.raises(ValueError, match="one client id"):
        aggregate_round("median", ups, RoundContext(ids[:2]))
