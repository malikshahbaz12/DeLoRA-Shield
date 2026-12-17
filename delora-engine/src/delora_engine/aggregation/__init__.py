"""Aggregators (FR-8 baseline, I-09 robust baselines, P2-08 client-level baselines)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import partial

import numpy as np

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import Aggregator
from delora_engine.aggregation.baselines import (
    FoolsGold,
    default_krum_f,
    fltrust,
    multi_krum,
    root_update_from_references,
)
from delora_engine.aggregation.fedavg import fedavg
from delora_engine.aggregation.product import factor_averaging_error, product_mean_svd
from delora_engine.aggregation.robust import coordinate_median, trimmed_mean

#: aggregators that need the round's context (client ids, history, server update): use
#: :func:`aggregate_round`
CONTEXT_AGGREGATORS = ("krum", "foolsgold", "fltrust", "product_mean_svd")


def get_aggregator(name: str, *, beta: float = 0.2) -> Aggregator:
    """Coordinate-wise aggregator by name: fedavg | median | trimmed_mean."""
    table: dict[str, Aggregator] = {
        "fedavg": fedavg,
        "median": coordinate_median,
        "trimmed_mean": partial(trimmed_mean, beta=beta),
    }
    if name in CONTEXT_AGGREGATORS:
        raise ValueError(f"{name!r} needs the round's context: use aggregate_round")
    try:
        return table[name]
    except KeyError:
        known = sorted([*table, *CONTEXT_AGGREGATORS])
        raise KeyError(f"unknown aggregator {name!r}; known: {known}") from None


def aggregate(
    name: str, updates: Sequence[TensorDict], weights: Sequence[float] | None = None
) -> TensorDict:
    """Convenience wrapper around :func:`get_aggregator`."""
    return get_aggregator(name)(updates, weights)


@dataclass
class RoundContext:
    """What a client-level aggregator may use besides the updates (P2-08).

    ``client_ids`` are in the order of the updates. ``foolsgold`` keeps the FoolsGold history
    across rounds (one object per chain). ``root_update`` is FLTrust's server update
    (:func:`root_update_from_references`). ``krum_f`` defaults to :func:`default_krum_f`.
    ``global_adapter`` is the round's starting adapter (``product_mean_svd``). ``info`` receives
    diagnostics (``dropped_energy`` for ``product_mean_svd``).
    """

    client_ids: Sequence[str]
    beta: float = 0.2
    krum_f: int | None = None
    root_update: TensorDict | None = None
    foolsgold: FoolsGold = field(default_factory=FoolsGold)
    global_adapter: TensorDict | None = None
    info: dict[str, float] = field(default_factory=dict)


def aggregate_round(
    name: str,
    updates: Sequence[TensorDict],
    ctx: RoundContext,
    weights: Sequence[float] | None = None,
) -> tuple[TensorDict, dict[str, float] | None]:
    """(aggregate, client id -> weight) for any aggregator; the weights are None for the
    coordinate-wise ones, which never exclude a whole client."""
    if len(ctx.client_ids) != len(updates):
        raise ValueError("one client id per update is needed")
    if name not in CONTEXT_AGGREGATORS:
        return get_aggregator(name, beta=ctx.beta)(updates, weights), None
    w: np.ndarray
    if name == "product_mean_svd":
        if ctx.global_adapter is None:
            raise ValueError("product_mean_svd needs the round's global adapter")
        out, dropped = product_mean_svd(updates, ctx.global_adapter)
        ctx.info["dropped_energy"] = dropped
        return out, None
    if name == "krum":
        out, w = multi_krum(updates, f=ctx.krum_f)
    elif name == "foolsgold":
        out, w = ctx.foolsgold(updates, ctx.client_ids)
    else:
        if ctx.root_update is None:
            raise ValueError("fltrust needs the server update (the coordinator's references)")
        out, w = fltrust(updates, root_update=ctx.root_update)
    return out, {c: float(v) for c, v in zip(ctx.client_ids, w, strict=True)}


__all__ = [
    "CONTEXT_AGGREGATORS",
    "FoolsGold",
    "RoundContext",
    "aggregate",
    "aggregate_round",
    "coordinate_median",
    "default_krum_f",
    "factor_averaging_error",
    "fedavg",
    "fltrust",
    "get_aggregator",
    "multi_krum",
    "product_mean_svd",
    "root_update_from_references",
    "trimmed_mean",
]
