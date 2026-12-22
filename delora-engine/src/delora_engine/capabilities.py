"""What this engine build can do (I-27), for ``GET /api/v1/capabilities``.

Read-only metadata: it changes no firewall behaviour. A stage is reported available only when its
module says it is implemented (Stage 2 since P3-01, ADR-019; it runs when the policy has a
``stage2`` block). Every aggregator listed is
implemented (Multi-Krum, FoolsGold and FLTrust since P2-08; they run through
``aggregation.aggregate_round``).
"""

from __future__ import annotations

from typing import Any

from delora_engine.firewall import stage2_temporal

STAGES: tuple[tuple[str, str, str | None], ...] = (
    ("stage0", "Validation", None),
    ("stage1", "Spectral", None),
    ("stage2", "Temporal", "M4"),
)
AGGREGATORS: tuple[tuple[str, str, str | None], ...] = (
    ("fedavg", "FedAvg", None),
    ("median", "Coordinate-wise median", None),
    ("trimmed_mean", "Trimmed mean", None),
    ("krum", "Multi-Krum", None),
    ("foolsgold", "FoolsGold", None),
    ("fltrust", "FLTrust (class-reference server update)", None),
    ("product_mean_svd", "Product mean, rank-r SVD", None),
)


def stage_available(stage: str) -> bool:
    if stage in ("stage0", "stage1"):
        return True
    if stage == "stage2":
        return bool(stage2_temporal.IMPLEMENTED)
    return False


def capabilities() -> dict[str, Any]:
    return {
        "stages": [
            {
                "id": sid,
                "name": name,
                "available": stage_available(sid),
                "milestone": None if stage_available(sid) else milestone,
            }
            for sid, name, milestone in STAGES
        ],
        "aggregators": [
            {
                "id": aid,
                "name": name,
                "available": True,
                "milestone": milestone,
            }
            for aid, name, milestone in AGGREGATORS
        ],
    }
