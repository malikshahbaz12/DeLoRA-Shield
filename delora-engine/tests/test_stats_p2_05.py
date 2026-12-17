"""P2-05: interval estimates against known values."""

from __future__ import annotations

import math

import numpy as np
import pytest

from delora_engine.evaluation.stats import bootstrap, fmt_interval, wilson


@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [
        # Closed forms: k = 0 gives high = z^2 / (n + z^2); k = n mirrors it; k = n/2 is
        # symmetric about 0.5 with half-width z sqrt(1/(4n) + z^2/(4n^2)) / (1 + z^2/n).
        (0, 10, 0.0, 0.27753),
        (10, 10, 0.72247, 1.0),
        (5, 10, 0.23659, 0.76341),
    ],
)
def test_wilson_known_values(k: int, n: int, low: float, high: float) -> None:
    iv = wilson(k, n)
    assert iv.estimate == pytest.approx(k / n)
    assert iv.low == pytest.approx(low, abs=5e-5)
    assert iv.high == pytest.approx(high, abs=5e-5)


@pytest.mark.parametrize(("k", "n"), [(1, 20), (7, 9), (81, 263), (180, 180), (3, 300)])
def test_wilson_bounds_are_the_roots_of_the_score_equation(k: int, n: int) -> None:
    """(p - k/n)^2 = z^2 p (1 - p) / n, solved independently as a quadratic in p."""
    z2 = 1.959963984540054**2
    ph = k / n
    roots = np.sort(np.roots([1 + z2 / n, -(2 * ph + z2 / n), ph * ph]).real)
    iv = wilson(k, n)
    assert iv.low == pytest.approx(max(0.0, roots[0]), abs=1e-12)
    assert iv.high == pytest.approx(min(1.0, roots[1]), abs=1e-12)


def test_wilson_edge_cases() -> None:
    assert math.isnan(wilson(0, 0).estimate)
    with pytest.raises(ValueError):
        wilson(3, 2)


def test_bootstrap_is_reproducible_and_brackets_the_mean() -> None:
    x = np.random.default_rng(1).normal(loc=2.0, scale=1.0, size=200)
    a = bootstrap(x, seed=7)
    b = bootstrap(x, seed=7)
    assert a == b
    assert a.low < a.estimate < a.high
    assert a.estimate == pytest.approx(float(np.mean(x)))
    # Normal-theory interval of a mean: +/- 1.96 s / sqrt(n); the bootstrap is close to it.
    se = float(np.std(x, ddof=1)) / np.sqrt(len(x))
    assert a.low == pytest.approx(a.estimate - 1.96 * se, abs=0.03)
    assert a.high == pytest.approx(a.estimate + 1.96 * se, abs=0.03)


def test_bootstrap_of_a_constant_is_degenerate() -> None:
    iv = bootstrap([0.5] * 9)
    assert (iv.low, iv.estimate, iv.high) == (0.5, 0.5, 0.5)


def test_bootstrap_refuses_too_few_resamples() -> None:
    with pytest.raises(ValueError, match="10000"):
        bootstrap([1.0, 2.0], resamples=999)


def test_format() -> None:
    assert fmt_interval(wilson(5, 10)) == "50.0% [23.7, 76.3], n=10"
    assert fmt_interval(wilson(0, 0)) == "n/a"
    assert fmt_interval(bootstrap([0.84] * 9), pct=False, nd=2) == "0.84 [0.84, 0.84], n=9"
