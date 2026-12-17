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
    #: run by a comparison that names no arms (the four I-32 arms)
    default: bool = True
    #: needs real mode (FLTrust's server update is the coordinator's class references)
    real_only: bool = False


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
    # P2-08 client-level baselines (delora_engine.aggregation.baselines), opt-in by id
    Arm("krum", "Multi-Krum (no firewall)", "krum", firewall=False, default=False),
    Arm("foolsgold", "FoolsGold (no firewall)", "foolsgold", firewall=False, default=False),
    Arm(
        "fltrust",
        "FLTrust, class-reference server update (no firewall)",
        "fltrust",
        firewall=False,
        default=False,
        real_only=True,
    ),
    # P2-09: mean of the products, truncated to rank r by SVD (not FedEx-LoRA), opt-in by id
    Arm(
        "product_mean_svd",
        "Product mean, rank-r SVD (no firewall)",
        "product_mean_svd",
        firewall=False,
        default=False,
    ),
    Arm(
        "firewall_product_mean_svd",
        "DeLoRA-Shield firewall + product mean, rank-r SVD",
        "product_mean_svd",
        firewall=True,
        default=False,
    ),
)
ARM_BY_ID = {a.id: a for a in ARMS}
DEFAULT_ARM_IDS = [a.id for a in ARMS if a.default]


def trimmed_beta() -> float:
    """The project's trim fraction per end: the simulator's configured default (I-08)."""
    return float(SimulationSettings.model_fields["trimmed_beta"].default)
