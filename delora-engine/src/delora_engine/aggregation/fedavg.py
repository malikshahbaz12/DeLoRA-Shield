"""FedAvg: sample-weighted mean (McMahan et al., 2017)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import check_updates, stack


def fedavg(updates: Sequence[TensorDict], weights: Sequence[float] | None = None) -> TensorDict:
    """Weighted mean; ``weights`` default to equal (use sample counts from metadata)."""
    names = check_updates(updates)
    w = np.ones(len(updates)) if weights is None else np.asarray(weights, dtype=np.float64)
    if w.shape != (len(updates),) or (w < 0).any() or w.sum() <= 0:
        raise ValueError("weights must be non-negative, one per update, with a positive sum")
    w = w / w.sum()
    return {k: np.tensordot(w, stack(updates, k), axes=1).astype(np.float32) for k in names}
