"""Aggregator interface (IF-ENGINE-2): aggregate(updates, weights) -> delta.

Aggregators operate on LoRA factor deltas, tensor by tensor and coordinate by coordinate.
Averaging the factors (not the products) is the standard FedIT/FedAvg-on-LoRA practice; the
difference is noted in ARCHITECTURE.md.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt

from delora_common.artifacts import TensorDict

Aggregator = Callable[[Sequence[TensorDict], Sequence[float] | None], TensorDict]


def stack(updates: Sequence[TensorDict], name: str) -> npt.NDArray[np.float64]:
    """Stack one tensor across clients, shape (n, *tensor_shape), float64."""
    return np.stack([u[name].astype(np.float64) for u in updates])


def check_updates(updates: Sequence[TensorDict]) -> list[str]:
    """Validate a non-empty list with identical names/shapes; return sorted tensor names."""
    if not updates:
        raise ValueError("cannot aggregate an empty list of updates")
    names = sorted(updates[0])
    for u in updates[1:]:
        if sorted(u) != names or any(u[k].shape != updates[0][k].shape for k in names):
            raise ValueError("updates disagree on tensor names or shapes")
    return names
