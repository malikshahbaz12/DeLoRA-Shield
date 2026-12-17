"""What this engine build can do (I-27), for ``GET /api/v1/capabilities``.

Read-only metadata: it changes no firewall behaviour. A stage is reported available only when its
module says it is implemented (Stage 2 is an interface stub until M4); an aggregator is available
unless it is one of the interface-only baselines in ``aggregation.planned`` (Krum and FoolsGold,
which raise NotImplementedError until M7).
"""

from __future__ import annotations

from typing import Any

from delora_engine.aggregation import planned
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
    ("krum", "Krum", "M7"),
    ("foolsgold", "FoolsGold", "M7"),
)
_PLANNED_AGGREGATORS = {name for name in ("krum", "foolsgold") if hasattr(planned, name)}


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
                "available": aid not in _PLANNED_AGGREGATORS,
                "milestone": milestone if aid in _PLANNED_AGGREGATORS else None,
            }
            for aid, name, milestone in AGGREGATORS
        ],
    }
