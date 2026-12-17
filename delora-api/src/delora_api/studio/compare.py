"""Aggregator comparison arms (I-32).

A comparison runs one frozen scenario (same roster, same seed) once per arm. The arms differ only
in how a round's updates become the next global adapter; every aggregator is the engine's own
(``delora_engine.aggregation``), unchanged. The firewall arm screens updates first and aggregates
only those it allowed; baseline arms aggregate every update without screening.
"""

from __future__ import annotations

from dataclasses import dataclass

from delora_common.config import SimulationSettings


@dataclass(frozen=True)
class Arm:
    id: str
    label: str
    aggregator: str
    firewall: bool


ARMS: tuple[Arm, ...] = (
    Arm("fedavg", "FedAvg (no firewall)", "fedavg", firewall=False),
    Arm("median", "Coordinate median (no firewall)", "median", firewall=False),
    Arm("trimmed_mean", "Trimmed mean (no firewall)", "trimmed_mean", firewall=False),
    Arm(
        "firewall_trimmed_mean",
        "DeLoRA-Shield firewall + trimmed mean",
        "trimmed_mean",
        firewall=True,
    ),
)
ARM_BY_ID = {a.id: a for a in ARMS}


def trimmed_beta() -> float:
    """The project's trim fraction per end: the simulator's configured default (I-08)."""
    return float(SimulationSettings.model_fields["trimmed_beta"].default)
