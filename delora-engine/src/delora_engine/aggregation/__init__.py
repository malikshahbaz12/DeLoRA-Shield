"""Aggregators (FR-8 baseline and I-09 baselines)."""

from __future__ import annotations

from collections.abc import Sequence
from functools import partial

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import Aggregator
from delora_engine.aggregation.fedavg import fedavg
from delora_engine.aggregation.planned import foolsgold, krum
from delora_engine.aggregation.robust import coordinate_median, trimmed_mean


def get_aggregator(name: str, *, beta: float = 0.2) -> Aggregator:
    """Aggregator by name: fedavg | median | trimmed_mean | krum | foolsgold."""
    table: dict[str, Aggregator] = {
        "fedavg": fedavg,
        "median": coordinate_median,
        "trimmed_mean": partial(trimmed_mean, beta=beta),
        "krum": krum,
        "foolsgold": foolsgold,
    }
    try:
        return table[name]
    except KeyError:
        raise KeyError(f"unknown aggregator {name!r}; known: {sorted(table)}") from None


def aggregate(
    name: str, updates: Sequence[TensorDict], weights: Sequence[float] | None = None
) -> TensorDict:
    """Convenience wrapper around :func:`get_aggregator`."""
    return get_aggregator(name)(updates, weights)


__all__ = [
    "aggregate",
    "coordinate_median",
    "fedavg",
    "foolsgold",
    "get_aggregator",
    "krum",
    "trimmed_mean",
]
