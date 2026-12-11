"""Coordinate-wise robust aggregators: median and trimmed mean (Yin et al., 2018).

Both ignore sample weights (they are order statistics) and are permutation-invariant.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import check_updates, stack


def coordinate_median(
    updates: Sequence[TensorDict], weights: Sequence[float] | None = None
) -> TensorDict:
    """Coordinate-wise median. Breaks down once attackers exceed 50%."""
    del weights
    names = check_updates(updates)
    return {k: np.median(stack(updates, k), axis=0).astype(np.float32) for k in names}


def trimmed_mean(
    updates: Sequence[TensorDict], weights: Sequence[float] | None = None, *, beta: float = 0.2
) -> TensorDict:
    """Drop ``floor(beta * n)`` smallest and largest values per coordinate, then average.

    ``beta`` is the fraction trimmed from EACH end (0 <= beta < 0.5); beta = 0 is the plain mean.
    """
    del weights
    if not 0.0 <= beta < 0.5:
        raise ValueError(f"beta must be in [0, 0.5), got {beta}")
    names = check_updates(updates)
    n = len(updates)
    t = math.floor(beta * n)
    out: TensorDict = {}
    for k in names:
        s = np.sort(stack(updates, k), axis=0)
        out[k] = s[t : n - t].mean(axis=0).astype(np.float32)
    return out
