"""``GET /api/v1/capabilities`` (I-27): what this deployment can do, so the console reads it
instead of hardcoding it. Stages and aggregators come from the engine
(``delora_engine.capabilities``), attacks from the client attack registry
(``delora_client.attacks.attack_catalog``) with each parameter's JSON schema and range; the rest
from settings (lab, studio, auth, chain)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from delora_api import __version__, chain
from delora_api.auth.roles import ROLE_NAMES
from delora_api.lab.models import ALPHAS, LabJobRequest
from delora_api.settings import Settings
from delora_api.studio.compare import ARMS, trimmed_beta
from delora_api.studio.models import MAX_REAL_NODES, MAX_ROUNDS, MAX_SYNTHETIC_NODES
from delora_api.studio.presets import PRESETS
from delora_client.simulation.roster import NodeProfile


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StageCapability(_M):
    id: Literal["stage0", "stage1", "stage2"]
    name: str
    available: bool = Field(description="True only if the engine reports the stage implemented.")
    milestone: str | None = Field(description="When an unavailable stage arrives, e.g. M4.")


class AggregatorCapability(_M):
    id: str
    name: str
    available: bool
    milestone: str | None


class AttackParam(BaseModel):
    """One AttackSettings field, as JSON schema (type, default, minimum/maximum or
    exclusiveMinimum, enum, minLength, anyOf for optional values)."""

    model_config = ConfigDict(extra="allow")

    name: str
    title: str | None = None
    description: str | None = None
    type: str | None = None
    default: Any = None


class AttackCapability(_M):
    id: str
    label: str
    description: str
    implemented: bool
    milestone: str | None
    params: list[AttackParam]


class Range(_M):
    min: float
    max: float
    step: float | None = None


class LabLimits(_M):
    n_clients: Range
    attacker_ratio: Range
    dirichlet_alpha: list[float]
    rounds: Range
    seed: Range


class LabCapability(_M):
    enabled: bool
    worker_online: bool = Field(description="A worker heartbeat is newer than the stale limit.")
    modes: list[Literal["synthetic", "real"]]
    attacks: list[str] = Field(description="Attack ids a lab job accepts (a subset of attacks).")
    limits: LabLimits


class StudioLimits(_M):
    synthetic_nodes: int = Field(description="Most nodes in a synthetic scenario.")
    real_nodes: int = Field(description="Most nodes in a real (LoRA training) scenario.")
    rounds: int = Field(description="Most rounds in a session.")
    sample_count: Range = Field(description="A node's local training samples.")
    dirichlet_alpha: list[float] = Field(description="Label-skew choices the console offers.")


class ArmInfo(_M):
    id: str
    label: str
    aggregator: str = Field(description="Engine aggregator (delora_engine.aggregation).")
    firewall: bool = Field(description="True: only the updates the firewall allowed are merged.")
    trimmed_beta: float | None = Field(description="Trim fraction per end (trimmed mean only).")


class StudioCapability(_M):
    enabled: bool = Field(description="Shares the lab switch (DELORA_LAB_ENABLED).")
    milestone: str | None = Field(description="Set while the Studio is not built yet.")
    modes: list[Literal["synthetic", "real"]]
    limits: StudioLimits
    presets: list[str] = Field(description="Preset ids (GET /studio/presets for details).")
    comparison_arms: list[ArmInfo] = Field(
        description="Aggregator comparison arms (I-32), in display order."
    )


class AuthCapability(_M):
    mode: Literal["none", "password"] = Field(
        description="none: local mode, no sign-in (loopback only); password: accounts (I-33)."
    )
    roles: list[str] = Field(description="Roles, least to most: viewer, analyst, operator, admin.")
    idle_timeout_s: int | None = Field(description="Server mode: idle sign-out after this long.")


class ChainCapability(_M):
    available: bool = Field(description="Contracts are deployed or simulated.")
    mode: str
    network: str | None


class Capabilities(_M):
    api_version: str
    deployment_mode: Literal["local", "server"]
    stages: list[StageCapability]
    attacks: list[AttackCapability]
    aggregators: list[AggregatorCapability]
    run_modes: list[Literal["synthetic", "real"]] = Field(
        description="How updates can be produced: synthetic vectors or real LoRA training."
    )
    lab: LabCapability
    studio: StudioCapability
    auth: AuthCapability
    chain: ChainCapability


def _field_range(model: type[BaseModel], field: str) -> Range:
    lo = hi = None
    for meta in model.model_fields[field].metadata:
        lo = getattr(meta, "ge", lo)
        hi = getattr(meta, "le", hi)
    assert lo is not None and hi is not None, field
    return Range(min=lo, max=hi)


def _range(field: str) -> Range:
    return _field_range(LabJobRequest, field)


def lab_limits() -> LabLimits:
    ratio = _range("attacker_ratio")
    return LabLimits(
        n_clients=_range("n_clients"),
        attacker_ratio=Range(min=ratio.min, max=ratio.max, step=0.1),
        dirichlet_alpha=list(ALPHAS),
        rounds=_range("rounds"),
        seed=_range("seed"),
    )


def build(settings: Settings, worker_online: bool) -> Capabilities:
    from typing import get_args

    from delora_client.attacks import attack_catalog
    from delora_engine.capabilities import capabilities as engine_capabilities

    engine = engine_capabilities()
    ch = chain.status(settings)
    modes: list[Literal["synthetic", "real"]] = ["synthetic", "real"]
    return Capabilities(
        api_version=__version__,
        deployment_mode=settings.MODE,
        stages=[StageCapability(**s) for s in engine["stages"]],
        attacks=[AttackCapability(**a) for a in attack_catalog()],
        aggregators=[AggregatorCapability(**a) for a in engine["aggregators"]],
        run_modes=modes,
        lab=LabCapability(
            enabled=settings.LAB_ENABLED,
            worker_online=worker_online,
            modes=modes,
            attacks=list(get_args(LabJobRequest.model_fields["attack"].annotation)),
            limits=lab_limits(),
        ),
        studio=StudioCapability(
            enabled=settings.LAB_ENABLED,
            milestone=None,
            modes=modes,
            limits=StudioLimits(
                synthetic_nodes=MAX_SYNTHETIC_NODES,
                real_nodes=MAX_REAL_NODES,
                rounds=MAX_ROUNDS,
                sample_count=_field_range(NodeProfile, "sample_count"),
                dirichlet_alpha=list(ALPHAS),
            ),
            presets=list(PRESETS),
            comparison_arms=[
                ArmInfo(
                    id=a.id,
                    label=a.label,
                    aggregator=a.aggregator,
                    firewall=a.firewall,
                    trimmed_beta=trimmed_beta() if a.aggregator == "trimmed_mean" else None,
                )
                for a in ARMS
            ],
        ),
        auth=AuthCapability(
            mode="password" if settings.MODE == "server" else "none",
            roles=list(ROLE_NAMES),
            idle_timeout_s=settings.SESSION_IDLE_S if settings.MODE == "server" else None,
        ),
        chain=ChainCapability(
            available=ch.mode != "not_deployed", mode=ch.mode, network=ch.network
        ),
    )
