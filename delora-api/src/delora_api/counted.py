"""The count behind a rate and how sure it makes the rate (ADR-008: a rate is not shown alone)."""

from __future__ import annotations

from delora_api.schemas import RateCount
from delora_engine.evaluation.stats import wilson


def counted(k: int, n: int) -> RateCount | None:
    """``k`` of ``n``; None when there was nothing to count."""
    if n == 0:
        return None
    i = wilson(k, n)
    return RateCount(k=k, n=n, low=i.low, high=i.high)
