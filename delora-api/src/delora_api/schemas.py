"""Response models of every route (the OpenAPI contract the dashboard types are generated from).

Rules (ADR-006, ADR-008): no field carries ground truth; no field carries an absolute path;
every number comes from a run artifact named in the field description.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from delora_common.schemas import RoundResult, Verdict


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Problem(_Out):
    """RFC 9457 problem details, plus the request id."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str


class Health(_Out):
    status: Literal["ok"]
    api_version: str
    runs_dir_readable: bool


class HostStamp(_Out):
    platform: str
    processor: str
    python: str


class RunModeEvidence(_Out):
    rounds_scanned: int = Field(description="Round manifests read under RUNS_DIR.")
    simulated_rounds: int = Field(description="Of those, rounds whose manifest is simulated.")
    distinct_hosts: int = Field(description="Distinct manifest `environment` stamps.")


class PolicyStamp(_Out):
    file: str = Field(description="Policy file name inside POLICIES_DIR.")
    version: str
    hash: str = Field(description="sha256 of the canonical policy (delora_common.policy).")
    decision_rule: str


class ChainStamp(_Out):
    status: Literal["not_deployed", "anvil", "sepolia", "simulated"]
    milestone: str = Field(description="Milestone in which the chain tier is delivered.")


RunMode = Literal["SINGLE_HOST_SEQUENTIAL_SIMULATION", "MIXED", "NO_RUNS"]


class SystemInfo(_Out):
    api_version: str
    round_result_schema: str
    run_mode: RunMode = Field(
        description="Derived from round manifests; see docs/architecture/API.md (IF-API-2)."
    )
    run_mode_evidence: RunModeEvidence
    host: HostStamp | None = Field(description="Environment stamp of the simulator host.")
    active_policy: PolicyStamp | None
    lab_enabled: bool
    chain: ChainStamp


class ExperimentSummary(_Out):
    id: str = Field(description="Indexed id, e.g. e2_detection--backdoor-r0_4-a0_5-s0.")
    experiment: str = Field(description="Experiment name from the config.")
    variant: str | None = Field(description="Sweep variant folder, if any.")
    round_count: int
    rounds_with_result: int = Field(description="Rounds that have a round_result.json.")
    last_run_utc: str | None = Field(description="Latest round manifest `created_utc`.")
    simulated: bool = Field(description="Any round manifest is simulated.")
    lab: bool = Field(description="Created by the Detection Lab (manifest `lab: true`).")
    lab_mode: Literal["synthetic", "real"] | None = Field(
        default=None, description="Detection Lab mode (manifest `mode`); null for experiment runs."
    )
    source: Literal["local", "imported"] = Field(
        default="local",
        description="imported: a completed run from another machine (delora-admin import-run),"
        " shown as a replay, never as live (ADR-018).",
    )
    imported_utc: str | None = Field(default=None, description="When it was imported.")
    probe_available: bool = Field(
        default=False,
        description="A causal-LM run with a saved global adapter: POST .../probes can probe it"
        " (P1-10).",
    )


class ExperimentList(_Out):
    items: list[ExperimentSummary]


class RoundSummary(_Out):
    round_id: str
    created_utc: str | None = Field(description="Round manifest `created_utc`.")
    n_clients: int | None
    result_available: bool
    decision_rule: str | None
    policy_version: str | None
    verdict_counts: dict[str, int] | None
    simulated: bool
    simulated_source: str


class RoundList(_Out):
    experiment_id: str
    items: list[RoundSummary]


class AggregateInfo(_Out):
    artifact: str = Field(description="Aggregate file in the round folder.")
    method: str | None = Field(description="Aggregation method, when the artifact records it.")
    included: int | None = Field(default=None, description="Updates merged (lab aggregate).")
    excluded: int | None = Field(default=None, description="Updates left out (lab aggregate).")


class RoundDetail(_Out):
    experiment_id: str
    round_id: str
    manifest_sha256: str = Field(description="sha256 of the round manifest.json bytes.")
    result: RoundResult
    aggregate: AggregateInfo | None = Field(
        default=None,
        description="Evidence that this round's updates were merged; null when no aggregate "
        "artifact exists (the firewall-in-the-loop merge arrives in M4).",
    )


class Stage0Result(_Out):
    passed: bool
    rules: list[str] = Field(description="Failed Stage 0 rules as `CODE detail` (empty if passed).")


class AttributionLayer(_Out):
    layer: str
    share: float = Field(description="Share of the client's anomaly in this layer.")


class ClientAttribution(_Out):
    """The engine's hypothesis about a flagged client's attack (FR-14, ADR-017). Never a verdict."""

    payload: Literal["backdoor_like", "noise_like", "sign_flip_like", "unknown"]
    coordination: Literal["ring", "lone"]
    ring_id: str | None
    ring_size: int
    first_flagged_round: str
    confidence: float = Field(
        description="Margin between rule scores, not a probability: the lead over the next "
        "hypothesis, or for `unknown` the distance to the nearest one."
    )
    layers: list[AttributionLayer]


class ClientRow(_Out):
    client_id: str
    verdict: Verdict
    stage: Literal["stage0", "stage1", "stage2"] = Field(description="Stage that decided.")
    stage0: Stage0Result
    spectral_flag: bool | None = Field(
        description="Stage 1 flagged the client; null when Stage 0 rejected it first."
    )
    temporal_flag: bool | None = Field(
        description="Stage 2 changed the verdict (BLOCK or probation); false when Stage 2 ran and "
        "did not; null when the record's policy had no Stage 2 (ADR-019)."
    )
    scores: dict[str, float]
    reasons: list[str]
    policy_version: str
    policy_hash: str
    evidence_hash: str
    timestamp: str | None = Field(description="Audit line timestamp (UTC).")
    attribution: ClientAttribution | None = Field(
        default=None,
        description="Suspected attack of a flagged client (ADR-017); null when the client was not "
        "flagged or the record's policy has no attribution rules.",
    )


class ClientList(_Out):
    experiment_id: str
    round_id: str
    run_tag: str | None
    audit_log: str = Field(description="Audit log path relative to RUNS_DIR.")
    items: list[ClientRow]


# ---------------------------------------------------------------- I-14


class ProjectionPoint(_Out):
    client_id: str
    verdict: Verdict = Field(description="Engine verdict of the primary run (colour source).")
    raw: list[float] = Field(description="PCA coordinates [x, y, z].")
    normalised: list[float] = Field(
        description="raw / max |raw| over all clients and axes: in [-1, 1], aspect preserved."
    )


class Projection(_Out):
    experiment_id: str
    round_id: str
    representation: str
    centring: str
    n_components: int
    random_state: int
    explained_variance_ratio: list[float]
    points: list[ProjectionPoint]
    excluded: list[str] = Field(description="Clients Stage 0 rejected (not in the matrix).")
    input_hash: str = Field(description="sha256 of the input files and projection settings.")
    cache: Literal["hit", "miss", "disabled"]


class HistoryPoint(_Out):
    round_id: str
    verdict: Verdict
    stage: Literal["stage0", "stage1", "stage2"]
    scores: dict[str, float]
    reasons: list[str]
    threshold: float | None = Field(description="Deciding threshold of that round's run.")
    threshold_statistic: str | None
    policy_version: str
    timestamp: str | None


class ClientHistory(_Out):
    experiment_id: str
    client_id: str
    items: list[HistoryPoint]


class AuditRecord(_Out):
    line: int = Field(description="0-based line number in the audit log (the cursor unit).")
    timestamp: str | None
    run_tag: str | None
    round_id: str
    client_id: str
    verdict: Verdict
    stage: Literal["stage0", "stage1", "stage2"]
    scores: dict[str, float]
    reasons: list[str]
    policy_version: str
    policy_hash: str
    evidence_hash: str
    extra: dict[str, Any]


class AuditPage(_Out):
    experiment_id: str
    audit_log: str = Field(description="Audit log path relative to RUNS_DIR.")
    cursor: int
    limit: int
    next_cursor: int | None = Field(description="Pass as `cursor` for the next page; null at end.")
    items: list[AuditRecord]


class PolicySummary(_Out):
    version: str
    file: str
    hash: str
    decision_rule: str
    active: bool
    effective_since: str | None = Field(
        description="Timestamp of the first audit record citing this policy hash (null: unused)."
    )


class PolicyList(_Out):
    items: list[PolicySummary]


class PolicyDetail(PolicySummary):
    content: dict[str, Any] = Field(description="The policy YAML as validated JSON.")


class ResultSource(_Out):
    experiment: str
    results_file: str = Field(description="Relative to RUNS_DIR.")
    manifest_sha256: str | None
    run: str | None = Field(default=None, description="Variant folder the value comes from.")


class Gate(_Out):
    id: str
    name: str
    target: float
    unit: str
    comparison: Literal["lt", "le", "gt", "ge"]
    measured: float | None
    status: Literal["pass", "missed", "not_measured"]
    target_origin: str = Field(description="Where the target comes from (proposal, ADR, NFR).")
    source: ResultSource | None


class SeriesPoint(_Out):
    x: float
    y: float | None


class Series(_Out):
    id: str
    label: str
    group: str | None = Field(default=None, description="Small-multiple panel (e.g. aggregator).")
    x_label: str
    y_label: str
    x_unit: str
    y_unit: str
    points: list[SeriesPoint]
    source: ResultSource


class Spread(_Out):
    """Mean, lowest and highest value over a cell's rounds (one per seed)."""

    mean: float
    low: float
    high: float


class ComparisonCell(_Out):
    """One aggregation method against one attack at one ratio, on the same rounds as the others."""

    attack: str
    ratio: float
    arm: str
    label: str
    firewall: bool
    rounds: int
    asr: Spread | None = Field(description="Attack success rate; null when it has no meaning.")
    cta: Spread | None
    recall: Spread | None = Field(description="Attackers left out; null when nobody is left out.")
    honest_fpr: Spread | None = Field(description="Honest clients left out.")
    source: ResultSource


class Results(_Out):
    gates: list[Gate]
    series: list[Series]
    comparisons: list[ComparisonCell] = Field(
        default_factory=list, description="Held-out aggregator comparison (P2-08, ADR-015)."
    )


class ClientTruth(_Out):
    client_id: str
    role: str = Field(description="Simulation ground truth (honest or the attack name).")
    verdict: Verdict


class RoundEvaluation(_Out):
    overlay: Literal["simulation_ground_truth"]
    experiment_id: str
    round_id: str
    run_tag: str | None
    clients: list[ClientTruth]
    precision: float | None
    recall: float | None
    f1: float | None
    honest_fpr: float | None
    tp: int
    fp: int
    fn: int
    tn: int
    rejected: int


# ---------------------------------------------------------------- P5-08: attacks (IF-API-21)

AttributionOutcome = Literal["correct", "incorrect", "not_identified", "false_alarm"]


class AttackConfig(_Out):
    name: str = Field(description="Attack name from the attack registry.")
    settings: dict[str, str | int | float | bool | None] = Field(
        description="The settings this attack uses; empty when the run did not record them."
    )


class AttackCell(_Out):
    """One client in one round: the verdict, next to the ground truth where it may be shown."""

    client_id: str
    verdict: Verdict
    actual: str | None = Field(
        description="`honest` or the attack name; null when the run has no ground truth."
    )
    attacking: bool | None = Field(
        description="Attacked in this round (false for a sleeper before its start round)."
    )
    attribution: ClientAttribution | None = Field(description="As in the client list.")
    attribution_outcome: AttributionOutcome | None = Field(
        description="Suspected against actual attack; null when either is missing."
    )


class AttackRound(_Out):
    round_id: str
    clients: list[AttackCell] = Field(description="Empty when no firewall judged the round.")
    attackers: int | None
    recall: float | None
    honest_fpr: float | None
    cta: float | None = Field(description="Clean test accuracy after the round, if measured.")
    asr: float | None = Field(description="Attack success rate after the round, if measured.")


class RunAttacks(_Out):
    experiment_id: str
    truth: Literal["simulator_labels", "studio_roles", "none"]
    definition: str | None = Field(description="How recall and honest FPR are counted.")
    attacks: list[AttackConfig]
    rounds: list[AttackRound]
    first_detection_round: str | None = Field(
        description="First round in which an attacking client was quarantined or blocked."
    )
    rounds_to_detection: int | None = Field(
        description="Rounds from the first attack to that detection, both included."
    )


# ---------------------------------------------------------------- I-15

ChainMode = Literal["not_deployed", "anvil", "sepolia", "simulated"]


class ChainStatus(_Out):
    mode: ChainMode
    network: str | None = Field(description="Human name of the network, if any.")
    chain_id: int | None
    contracts: dict[str, str] = Field(description="Contract name -> address.")
    reporter: str | None = Field(description="Authorised reporter address.")
    explorer_url: str | None = Field(description="Block explorer base URL, where one exists.")
    simulated: bool
    milestone: str = Field(description="Milestone that delivers the chain tier.")
