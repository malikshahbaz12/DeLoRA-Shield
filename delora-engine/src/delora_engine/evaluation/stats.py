"""Interval estimates for reported metrics (P2-05; ADR-008 reporting rules).

* Proportions (recall, false-positive rate, accuracy): Wilson score interval
  (Wilson, JASA 1927; recommended over the normal approximation by Brown, Cai and DasGupta,
  Statistical Science 2001), exact at k = 0 and k = n where the normal interval collapses.
* Means and other statistics of per-round values (AUROC, per-round recall): percentile bootstrap
  with a fixed seed and at least 10,000 resamples, so every interval is reproducible.

Pure NumPy; no ground truth is read here.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

#: Two-sided 95% standard normal quantile.
Z95 = 1.959963984540054
MIN_RESAMPLES = 10_000


@dataclass(frozen=True)
class Interval:
    """A point estimate with a two-sided interval."""

    estimate: float
    low: float
    high: float
    n: int


def wilson(k: int, n: int, z: float = Z95) -> Interval:
    """Wilson score interval for k successes out of n trials (``n = 0`` gives NaNs)."""
    if k < 0 or n < 0 or k > n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        nan = float("nan")
        return Interval(nan, nan, nan, 0)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    low = 0.0 if k == 0 else max(0.0, centre - half)
    high = 1.0 if k == n else min(1.0, centre + half)
    return Interval(p, float(low), float(high), n)


def bootstrap(
    values: Sequence[float],
    statistic: Callable[[np.ndarray], float] = np.mean,
    *,
    resamples: int = MIN_RESAMPLES,
    level: float = 0.95,
    seed: int = 0,
) -> Interval:
    """Percentile bootstrap interval of ``statistic`` over ``values`` (resampled with
    replacement, ``resamples`` >= 10,000, fixed ``seed``). Empty input gives NaNs."""
    if resamples < MIN_RESAMPLES:
        raise ValueError(f"use at least {MIN_RESAMPLES} resamples, got {resamples}")
    x = np.asarray(values, dtype=np.float64)
    if x.size == 0:
        nan = float("nan")
        return Interval(nan, nan, nan, 0)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, size=(resamples, x.size))
    stats = np.array([statistic(x[row]) for row in idx])
    alpha = (1.0 - level) / 2.0
    lo, hi = np.quantile(stats, [alpha, 1.0 - alpha])
    return Interval(float(statistic(x)), float(lo), float(hi), int(x.size))


def fmt_interval(iv: Interval, *, pct: bool = True, nd: int = 1) -> str:
    """'62.5% [40.9, 80.0], n=16' (pct) or '0.84 [0.79, 0.88], n=9'."""
    if iv.n == 0 or np.isnan(iv.estimate):
        return "n/a"
    if pct:
        return (
            f"{100 * iv.estimate:.{nd}f}% [{100 * iv.low:.{nd}f}, {100 * iv.high:.{nd}f}], n={iv.n}"
        )
    return f"{iv.estimate:.{nd}f} [{iv.low:.{nd}f}, {iv.high:.{nd}f}], n={iv.n}"
