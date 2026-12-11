"""Adapter deltas: what a client actually submits each round (ADR-003, IF-CLIENT-2)."""

from __future__ import annotations

import numpy as np

from delora_common.artifacts import TensorDict


def adapter_delta(new: TensorDict, global_: TensorDict) -> TensorDict:
    """Per-tensor difference ``new - global_``. Names must match exactly."""
    if set(new) != set(global_):
        raise ValueError("adapter tensor names differ between new and global state")
    return {k: (new[k] - global_[k]).astype(np.float32) for k in sorted(new)}


def apply_delta(global_: TensorDict, delta: TensorDict) -> TensorDict:
    """``global_ + delta`` per tensor."""
    if set(delta) != set(global_):
        raise ValueError("delta tensor names differ from the global adapter")
    return {k: (global_[k] + delta[k]).astype(np.float32) for k in sorted(global_)}
