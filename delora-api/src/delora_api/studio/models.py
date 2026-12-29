"""Studio API models (I-29). Nodes reuse the client's roster models (``RosterNode``,
``NodeProfile``, ``DataProfile``), so the API validates exactly what the simulator accepts."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from delora_api.inputs import MAX_FILE_CHARS, PlainName, PlainText, ShortText, check_attack_params
from delora_api.schemas import RateCount
from delora_client.simulation.roster import NODE_ID_PATTERN, NodeProfile, RosterNode

# Limits (I-29): nodes per scenario by mode, and rounds per session.
MAX_SYNTHETIC_NODES = 60
MAX_REAL_NODES = 20
MAX_ROUNDS = 20

Mode = Literal["synthetic", "real"]
Role = Literal["honest", "malicious"]
SessionStatus = Literal[
    "ready", "queued", "running", "pausing", "paused", "stopping", "stopped", "finished", "failed"
]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


def max_nodes(mode: str) -> int:
    return MAX_REAL_NODES if mode == "real" else MAX_SYNTHETIC_NODES


class NodeProfileIn(NodeProfile):
    """A node's profile as it comes in: what the simulator accepts, within a session's limits."""

    attack: ShortText | None = Field(None, description="Registry attack id (malicious only).")
    attack_params: Annotated[dict[str, Any], AfterValidator(check_attack_params)] = Field(
        default_factory=dict,
        description="AttackSettings fields the attack reads; their limits are in the capabilities.",
    )
    start_round: int = Field(0, ge=0, le=MAX_ROUNDS, description="Sleeper: first round it attacks.")


class RosterNodeIn(RosterNode):
    """A node as it comes in. One that was stored before there were limits is a RosterNode."""

    join_round: int = Field(0, ge=0, le=MAX_ROUNDS)
    leave_round: int | None = Field(
        None, ge=1, le=MAX_ROUNDS, description="First round it no longer takes part."
    )
    profile: NodeProfileIn = Field(default_factory=NodeProfileIn)  # type: ignore[arg-type]


class ScenarioIn(_M):
    name: PlainName
    description: PlainText = Field("", max_length=2000)
    mode: Mode = Field(
        "real",
        description="real: every node trains a LoRA adapter (default). synthetic: a fast preview"
        " with generated updates through the real firewall; not part of any result.",
    )
    seed: int = Field(0, ge=0, le=2**31 - 1)
    rounds: int = Field(5, ge=1, le=MAX_ROUNDS)


class ScenarioPatch(_M):
    name: PlainName | None = None
    description: PlainText | None = Field(None, max_length=2000)
    mode: Mode | None = None
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    rounds: int | None = Field(None, ge=1, le=MAX_ROUNDS)
    expected_revision: ShortText | None = Field(
        None,
        description="The ``revision`` of the scenario you read. If it was changed since, nothing is "
        "saved (409 scenario-changed). Without it the last save wins.",
    )


class ScenarioSummary(_M):
    id: str
    name: str
    description: str
    mode: Mode
    seed: int
    rounds: int
    n_nodes: int
    n_malicious: int = Field(description="Nodes you designated malicious.")
    rings: dict[str, int] = Field(description="Ring id -> members.")
    created_utc: str
    updated_utc: str


class Scenario(ScenarioSummary):
    revision: str = Field(
        description="Another one after every change of the scenario or its nodes. Compare it, do not "
        "read it."
    )
    nodes: list[RosterNode]
    warnings: list[str] = Field(
        description="Advisories, e.g. more than 60% malicious or a one-node ring."
    )


class ScenarioList(_M):
    items: list[ScenarioSummary]
    total: int = Field(description="Entries there are, whatever ``limit`` is.")


class NodePatch(_M):
    """Fields to change; ``leave_round: null`` clears it."""

    designated_role: Role | None = None
    join_round: int | None = Field(None, ge=0, le=MAX_ROUNDS)
    leave_round: int | None = Field(None, ge=1, le=MAX_ROUNDS)
    profile: NodeProfileIn | None = None


class NodeBulk(_M):
    """``count`` nodes with the same role and profile, named ``<id_prefix>-NN`` after the
    highest number already used with that prefix. With ``profile.ring_id`` they form one ring."""

    count: int = Field(..., ge=1, le=MAX_SYNTHETIC_NODES)
    id_prefix: str = Field("node", pattern=r"^[A-Za-z][A-Za-z0-9_]{0,20}$")
    designated_role: Role = "honest"
    join_round: int = Field(0, ge=0, le=MAX_ROUNDS)
    leave_round: int | None = Field(None, ge=1, le=MAX_ROUNDS)
    profile: NodeProfileIn = Field(default_factory=NodeProfileIn)  # type: ignore[arg-type]


class NodeList(_M):
    items: list[RosterNode]


class Preset(_M):
    id: str
    name: str
    description: str
    mode: Mode
    rounds: int
    n_nodes: int
    n_malicious: int
    available: bool
    milestone: str | None = Field(
        description="Why it is unavailable, e.g. the active policy has no Stage 2 block."
    )


class PresetList(_M):
    items: list[Preset]


class InstantiateIn(_M):
    name: PlainName | None = None
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    mode: Mode | None = Field(
        None, description="Override the preset's mode (real by default; synthetic = fast preview)."
    )


class SessionIn(_M):
    scenario_id: ShortText


class RunIn(_M):
    rounds: int = Field(..., ge=1, le=MAX_ROUNDS)


class ComparisonRef(_M):
    id: str
    arm: str = Field(description="Arm id, e.g. fedavg or firewall_trimmed_mean.")


class Session(_M):
    id: str
    scenario_id: str | None
    name: str
    mode: Mode
    seed: int
    status: SessionStatus
    rounds: int = Field(description="Rounds in the session (from the scenario snapshot).")
    current_round: int = Field(description="Rounds completed; the next round's index.")
    target_round: int | None = Field(description="Rounds completed when the current run stops.")
    experiment_id: str | None = Field(
        description="Run id of the session's rounds (studio--<id>); null for a baseline"
        " comparison arm, which runs no firewall and so is not a run."
    )
    comparison: ComparisonRef | None = Field(
        None, description="Set when the session is one arm of an aggregator comparison."
    )
    job_id: str | None
    error: str | None
    nodes: list[RosterNode] = Field(description="Roster for the next round.")
    created_utc: str
    updated_utc: str


class SessionList(_M):
    items: list[Session]
    total: int = Field(description="Entries there are, whatever ``limit`` is.")


class SessionName(_M):
    id: str
    name: str
    status: SessionStatus
    experiment_id: str | None = Field(
        description="Run id of the session's rounds; null for a baseline comparison arm."
    )
    created_utc: str
    updated_utc: str


class SessionNames(_M):
    items: list[SessionName] = Field(description="Newest first.")


class RoundNode(_M):
    node_id: str
    submitted_id: str = Field(description="The id the firewall saw (rotation changes it).")
    designated_role: Role = Field(description="The role you assigned (studio database only).")
    attacking: bool = Field(description="Malicious and past its start round in this round.")
    verdict: str | None = Field(description="None in a baseline arm: no firewall ran.")
    stage: str | None
    merged: bool
    reasons: list[str]


class SessionRound(_M):
    round_index: int
    round_id: str
    status: str
    experiment_id: str | None
    verdict_counts: dict[str, int]
    merged: int
    excluded: int
    wall_ms: float | None
    timing_ms: dict[str, float]
    nodes: list[RoundNode]
    started_utc: str | None
    finished_utc: str | None


class SessionRoundList(_M):
    items: list[SessionRound]


class Confusion(_M):
    """Designated role x outcome. Positive = excluded (not merged: quarantined, blocked or
    rejected)."""

    malicious_excluded: int
    malicious_merged: int
    honest_excluded: int
    honest_merged: int


class RoundScore(_M):
    round_index: int
    matrix: Confusion
    precision: float | None
    recall: float | None
    honest_fpr: float | None
    wall_ms: float | None


class Scoreboard(_M):
    session_id: str
    rounds_completed: int
    matrix: Confusion = Field(description="Summed over node-rounds.")
    precision: float | None = Field(description="Excluded nodes that you designated malicious.")
    recall: float | None = Field(description="Malicious node-rounds that were excluded.")
    honest_fpr: float | None = Field(description="Honest node-rounds that were excluded.")
    precision_count: RateCount | None = Field(
        default=None,
        description="The count behind `precision` and its 95% Wilson interval. The interval treats"
        " every update as independent; updates of one node in several rounds are not, so the real"
        " uncertainty is larger. Null when nothing was excluded.",
    )
    recall_count: RateCount | None = Field(
        default=None, description="As `precision_count`, for `recall`."
    )
    honest_fpr_count: RateCount | None = Field(
        default=None, description="As `precision_count`, for `honest_fpr`."
    )
    rounds: list[RoundScore]
    mean_wall_ms: float | None
    max_wall_ms: float | None
    definition: str


class TimelineCell(_M):
    round_index: int
    verdict: str | None = Field(description="None: the node did not take part.")
    submitted_id: str | None
    merged: bool | None


class TimelineNode(_M):
    node_id: str
    designated_role: Role
    cells: list[TimelineCell]


class TimelineRound(_M):
    round_index: int
    experiment_id: str | None
    verdict_counts: dict[str, int]
    wall_ms: float | None
    added: list[str] = Field(description="Nodes new in this round.")
    removed: list[str] = Field(description="Nodes in the previous round, not in this one.")
    changed: list[str] = Field(description="Nodes whose role or profile changed.")


class Timeline(_M):
    session_id: str
    rounds: list[TimelineRound]
    nodes: list[TimelineNode]


NODE_ID = NODE_ID_PATTERN


# ---------------------------------------------------------------- I-32: comparison


class ArmInfo(_M):
    id: str
    label: str
    aggregator: str = Field(description="Engine aggregator (delora_engine.aggregation).")
    firewall: bool = Field(description="True: only the updates the firewall allowed are merged.")


class ComparisonIn(_M):
    scenario_id: ShortText
    arms: list[ShortText] | None = Field(
        None,
        min_length=2,
        max_length=10,
        description="Arm ids from capabilities; default the four I-32 arms (FedAvg, median, "
        "trimmed mean, firewall + trimmed mean). FLTrust needs a real-mode scenario.",
    )


class ArmRound(_M):
    round_index: int
    malicious: int = Field(description="Node-rounds you designated malicious.")
    malicious_merged: int
    honest: int
    honest_excluded: int
    cta: float | None = Field(description="Clean test accuracy after the round (real mode).")
    asr: float | None = Field(description="Attack success rate after the round (real mode).")


class ComparisonArm(_M):
    arm: ArmInfo
    session: Session
    matrix: Confusion
    precision: float | None
    recall: float | None
    honest_fpr: float | None
    rounds: list[ArmRound]


class Comparison(_M):
    id: str
    scenario_id: str | None
    name: str
    mode: Mode
    seed: int
    rounds: int
    n_nodes: int
    n_malicious: int
    identical: bool = Field(
        description="Every arm started from the same scenario snapshot: roster and seed (checked)."
    )
    status: Literal["running", "finished", "stopped", "failed", "partial"]
    metrics: list[str] = Field(description="What the arms measure: detection; asr and cta in real.")
    note: str
    arms: list[ComparisonArm]
    created_utc: str


class ComparisonList(_M):
    items: list[Comparison]
    total: int = Field(description="Entries there are, whatever ``limit`` is.")


# ---------------------------------------------------------------- I-32: scenario files


class ScenarioImportIn(_M):
    yaml: str = Field(
        ...,
        max_length=MAX_FILE_CHARS,
        description="A scenario file (schema_version 1). The limit also holds for what the file "
        "says when everything it repeats with anchors is written out.",
    )
    dry_run: bool = Field(False, description="Only compute the diff; change nothing.")


class FieldChange(_M):
    field: str
    before: str | int | None
    after: str | int | None


class NodeChange(_M):
    node_id: str
    fields: list[str] = Field(description="Changed fields, e.g. join_round or profile.attack.")


class ScenarioDiff(_M):
    settings: list[FieldChange]
    added: list[str]
    removed: list[str]
    changed: list[NodeChange]
    unchanged: int


class ScenarioImportResult(_M):
    applied: bool
    diff: ScenarioDiff
    scenario: Scenario | None = Field(description="The scenario after the import (None: dry run).")
