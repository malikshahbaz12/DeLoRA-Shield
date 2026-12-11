"""Baselines planned for M7 (interfaces only at 40%)."""

from __future__ import annotations

from collections.abc import Sequence

from delora_common.artifacts import TensorDict


def krum(
    updates: Sequence[TensorDict], weights: Sequence[float] | None = None, *, f: int = 0
) -> TensorDict:
    """Krum (Blanchard et al., NeurIPS 2017): pick the update with the smallest sum of squared
    distances to its n - f - 2 nearest neighbours. Assumes f < n/2 - 1 Byzantine clients.
    Planned for M7.
    """
    raise NotImplementedError("krum is planned for M7 (benchmarks)")


def foolsgold(updates: Sequence[TensorDict], weights: Sequence[float] | None = None) -> TensorDict:
    """FoolsGold (Fung, Yoon, Beschastnikh, RAID 2020; arXiv 1808.04866): down-weight clients
    whose historical updates are mutually similar (Sybils). Needs per-client history keyed by
    client_id. Planned for M7.
    """
    raise NotImplementedError("foolsgold is planned for M7 (benchmarks)")
