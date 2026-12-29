"""Response models of every route (the OpenAPI contract the dashboard types are generated from).

Rules (ADR-006, ADR-008): no field carries ground truth; no field carries an absolute path;
every number comes from a run artifact named in the field description.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from delora_common.schemas import RoundResult, Threshold, Verdict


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
    engine_version: str = Field(description="Version of the firewall (delora_engine) behind it.")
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
    model: str | None = Field(
        default=None,
        description="Open-source model the clients trained, by its name in the model registry; "
        "null when the updates were generated or the run does not say.",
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
    included: int | None = Field(
        default=None,
        description="Updates merged, from the record of the merge (Studio and quick runs) or the "
        "state file of a run trained from the command line.",
    )
    excluded: int | None = Field(default=None, description="Updates left out, from the same.")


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


# ---------------------------------------------------------------- T3.12: how a model was made


class ModelSource(_Out):
    """The open-source model a run started from (N-12)."""

    name: str = Field(description="Name in the model registry, e.g. distilbert.")
    hf_id: str | None = Field(description="Repository on the Hugging Face Hub.")
    revision: str | None = Field(
        description="Commit of that repository; null when the run did not record it."
    )
    weights_sha256: str | None = Field(
        description="sha256 of the weights file that was used; null when not recorded."
    )


class DatasetSource(_Out):
    hf_id: str
    revision: str | None = Field(description="As for the model.")


class AdapterVersion(_Out):
    """One state of the shared LoRA adapter. On top of the open-source model it is the model."""

    artifact: str = Field(description="File in the round folder.")
    content_sha256: str = Field(
        description="sha256 of the adapter's numbers, worked out from the file. Two files with the "
        "same adapter have the same value, whatever round they were saved for."
    )
    intact: bool = Field(description="Equal to the value written into the file when it was saved.")


class LineageStep(_Out):
    """One round: from the adapter it started with to the one it made."""

    round_id: str
    created_utc: str | None
    started_from: AdapterVersion | None = Field(description="null: no readable file.")
    made: AdapterVersion | None = Field(
        description="null when nothing was merged, or when the merge was recorded but not saved."
    )
    continues: bool | None = Field(
        description="The round started from exactly what the round before it left behind; null for "
        "the first round, and when one of the two files is missing."
    )
    merge: Literal["allowed", "unscreened", "none"] = Field(
        description="allowed: the updates the firewall allowed. unscreened: every update, no "
        "firewall ran. none: nothing was merged, so the model stays what it was; `judged` says "
        "whether there are verdicts."
    )
    judged: bool = Field(default=False, description="The round has the firewall's verdicts.")
    method: str | None = Field(
        description="Aggregation method as recorded, or the recorded reason why nothing was merged."
    )
    nodes: int = Field(description="Nodes that sent an update.")
    merged: int | None = Field(
        description="Updates in the new model. 0: none was let in. null: the round was not to be "
        "merged, or the number is not recorded."
    )
    cta: float | None = Field(description="Clean test accuracy of the model the round made.")
    asr: float | None = Field(description="Attack success rate of the model the round made.")


class LineageNode(_Out):
    client_id: str
    update_sha256: str | None = Field(
        description="File hash the node declared; Stage 0 rejects a file that differs from it."
    )
    n_samples: int | None = Field(description="Training examples the node used.")
    train_seconds: float | None
    verdict: Verdict | None = Field(description="null when no firewall judged the round.")
    stage: Literal["stage0", "stage1", "stage2"] | None
    reasons: list[str]
    merged: bool | None = Field(description="In the new adapter; null when nothing was merged.")


class RoundLineage(_Out):
    """How the model after one round was made (IF-API-22)."""

    experiment_id: str
    round_id: str
    model: ModelSource | None = Field(
        description="null when the updates were generated and no model was trained, or when the run "
        "did not record it."
    )
    generator: str | None = Field(description="What made the updates of a synthetic run.")
    dataset: DatasetSource | None
    lora_r: int | None
    lora_alpha: float | None
    start_cta: float | None = Field(
        description="Clean test accuracy before the first round, if measured."
    )
    start_asr: float | None = Field(description="Attack success rate before the first round.")
    steps: list[LineageStep] = Field(description="Every round of the run so far, in order.")
    nodes: list[LineageNode] = Field(
        description="The nodes of this round, by id. Of a round that is under way or was abandoned: "
        "those that have trained, without a verdict."
    )
    under_way: bool = Field(
        default=False,
        description="The nodes are still training, or the firewall is at work: its verdicts are "
        "still to come.",
    )
    abandoned: bool = Field(
        default=False,
        description="The round ended before the firewall judged it: its session, live run or quick "
        "run is over, or, for a run from the command line, nothing was written for an hour.",
    )
    expected: int | None = Field(
        default=None,
        description="Of a round that is under way or was abandoned: how many nodes take part, if "
        "known.",
    )
    live: bool = Field(
        default=False,
        description="The nodes are programs on other computers, each with its own data, which the "
        "server does not know (ADR-023). Samples and seconds are what the nodes say.",
    )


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
    line: int = Field(
        description="Position of the line in the audit log, from 0 (the cursor unit). The console "
        "and the CSV file count lines from 1, as an editor does."
    )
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
    current: bool | None = Field(
        description="True: the record the round's result counts. False: an earlier scoring of the "
        "same round. Null: the round has no result, so nothing says which scoring counts."
    )


class AuditPage(_Out):
    experiment_id: str
    audit_log: str = Field(description="Audit log path relative to RUNS_DIR.")
    cursor: int
    limit: int
    next_cursor: int | None = Field(description="Pass as `cursor` for the next page; null at end.")
    total: int = Field(description="Records of this run that match the filters, on all pages.")
    earlier: int = Field(description="How many of `total` belong to an earlier scoring.")
    policies: list[str] = Field(
        description="Policy versions in this run's records, whatever the filters, oldest first."
    )
    unreadable: list[int] = Field(
        description="Lines of the log, numbered like `line`, that cannot be read, such as half a "
        "line after a power cut. Nobody can say which run or client they belong to."
    )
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
    can_quarantine: bool = Field(
        description="False: a measurement policy. Every score is computed, but the thresholds of "
        "its rule cannot be passed, so it never quarantines or blocks; it can only reject a file."
    )
    synthetic: bool = Field(
        default=False,
        description="True: calibrated on the synthetic generator (LAB_SYNTHETIC_POLICY). It "
        "decides generated rounds only, never trained updates.",
    )


class PolicyList(_Out):
    items: list[PolicySummary] = Field(description="The policies in POLICIES_DIR, newest first.")
    synthetic: PolicySummary | None = Field(
        default=None,
        description="The policy of synthetic rounds, which is not in POLICIES_DIR; null when this "
        "server has none.",
    )


class PolicyDetail(PolicySummary):
    content: dict[str, Any] = Field(description="The policy YAML as validated JSON.")
    infinite: dict[str, Literal["inf", "-inf"]] = Field(
        description="Parameters that are infinite, by path; JSON has no infinity, so `content` "
        "shows them as null, like a parameter that is not set."
    )


class ResultSource(_Out):
    experiment: str
    results_file: str = Field(description="Relative to RUNS_DIR.")
    manifest_sha256: str | None
    run: str | None = Field(default=None, description="Variant folder the value comes from.")


class RateCount(_Out):
    """The count a rate was made from (rate = k / n) and its 95% Wilson interval."""

    k: int
    n: int
    low: float
    high: float


class Gate(_Out):
    id: str
    name: str
    target: float
    unit: str
    comparison: Literal["lt", "le", "gt", "ge"]
    measured: float | None
    status: Literal["pass", "missed", "not_measured"]
    target_origin: str = Field(description="Where the target comes from (proposal, ADR, NFR).")
    metric: str | None = Field(
        description="What was measured: `stage1_seconds`, `recall` (attackers flagged), "
        "`honest_fpr` (honest clients flagged), `asr`, `cta`; null while no run measures it."
    )
    count: RateCount | None = Field(
        description="Null for a time, and for a rate whose run did not record its count."
    )
    rounds: int | None = Field(description="Rounds the measurement is taken over, if counted.")
    ratio: float | None = Field(
        description="Attacker ratio the measurement belongs to: the worst one for a gate over "
        "several ratios. Null when it is pooled."
    )
    source: ResultSource | None


class SeriesPoint(_Out):
    x: float
    y: float | None
    count: RateCount | None = Field(description="Null when y is not a rate the API can count.")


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
    recall_count: RateCount | None = Field(description="Attackers left out, over all rounds.")
    honest_fpr_count: RateCount | None = Field(description="Honest left out, over all rounds.")
    source: ResultSource


class Results(_Out):
    policy_version: str = Field(
        description="The policy whose rows count as the firewall in `gates` and `series`."
    )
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
    score: float | None = Field(
        description="The score named by the round's `score_key`; null when the client has none, "
        "e.g. after a rejection at Stage 0."
    )


class AttackRound(_Out):
    round_id: str
    clients: list[AttackCell] = Field(description="Empty when no firewall judged the round.")
    threshold: Threshold | None = Field(description="As in the round's result.")
    score_key: str | None = Field(
        description="Which of the client scores `clients[].score` is: the one the threshold is "
        "compared with or, when the threshold belongs to the whole round (decision rule v1), the "
        "spectral score. Null when Stage 1 did not run."
    )
    attackers: int | None = Field(
        description="Clients made to attack, also in a round no firewall judged; null when the "
        "run has no ground truth."
    )
    recall: float | None
    honest_fpr: float | None
    recall_count: RateCount | None = Field(description="Attackers caught, of how many.")
    honest_fpr_count: RateCount | None = Field(description="Honest clients caught by mistake.")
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
    stake: RunStake | None = Field(
        default=None,
        description="What the contracts did with it; null when the run is not settled there.",
    )


class RunStake(_Out):
    settled_rounds: int
    rounds: int = Field(description="Rounds that the bridge knows of, settled or not.")
    lost: dict[str, str] = Field(description="Client id to the DLORA it lost.")
    confiscated: str = Field(description="DLORA, as a decimal number.")
    burned: str
    redistributed: str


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
    bridge: ChainBridgeState | None = Field(
        default=None,
        description="The bridge that ran last on this database; null when none ever did.",
    )
    rules: ChainRules | None = Field(
        default=None,
        description="Read from the contracts by the bridge; null before it has seen them.",
    )


# ---------------------------------------------------------------- P5-07 (IF-API-25)

ChainRoundStatus = Literal["queued", "open", "settled", "failed"]
ChainPhase = Literal["commit", "reveal", "verifying", "finalized"]
ChainOutcome = Literal["clean", "slashed", "cancelled", "expired", "refused"]
ChainReport = Literal["proposed", "appealed", "executed", "cancelled"]
ChainClientState = Literal["waiting", "committed", "revealed", "missing", "slashed", "absent"]
ChainStepStatus = Literal["pending", "sent", "confirmed", "failed"]


class ChainBridgeState(_Out):
    state: Literal["starting", "running", "chain_down", "stopped"]
    message: str | None = Field(description="What it waits for, if anything.")
    heartbeat_utc: str
    block_number: int | None = Field(description="Last block it saw.")
    clock_offset_s: float | None = Field(
        description="The chain's clock minus the real one, in seconds. A local chain's clock can be"
        " moved forward, so deadlines are compared with this added."
    )
    confirmations: int = Field(description="Blocks before a transaction or an event counts.")
    fast_forward: bool = Field(description="It moves a local chain's clock instead of waiting.")
    auto_attach: Literal["off", "live", "new"] = Field(description="Runs it takes by itself.")
    store: Literal["local", "pinata"] = Field(description="Where revealed files are published.")


class ChainRules(_Out):
    minimum_stake: str = Field(description="DLORA a client must have staked, as a decimal number.")
    max_participants: int
    report_window_s: int
    dispute_window_s: int
    appeal_window_s: int
    operator: str = Field(description="Address that starts and finalises rounds.")
    reporter: str = Field(description="Address that may report clients.")
    arbiter: str = Field(description="Address that decides appeals.")


class ChainRun(_Out):
    run_id: str
    attached_by: Literal["cli", "auto"]
    first_round: str | None = Field(description="Rounds before this one are not settled.")
    problem: str | None = Field(description="Why the run does not move on, if it does not.")


class ChainRoundRow(_Out):
    run_id: str
    round_id: str
    number: int | None = Field(description="Its number on the chain; null before it is opened.")
    status: ChainRoundStatus = Field(
        description="queued: waits for the bridge. open: on the chain. settled: finished."
        " failed: a step failed too often and a person has to look."
    )
    phase: ChainPhase | None = Field(description="From confirmed events only.")
    outcome: ChainOutcome | None = Field(
        description="clean: nobody was reported. slashed. cancelled: the report was withdrawn after"
        " an appeal. expired: it was too late to report. refused: the validators did not agree (ADR-026)."
    )
    report_status: ChainReport | None
    clients: int = Field(description="Clients with a verdict in this round.")
    committed: int
    revealed: int
    missing: int = Field(description="Committed, and did not reveal in time.")
    reported: int = Field(description="Clients that the report names.")
    slashed: int
    burned: str | None = Field(description="DLORA, as a decimal number.")
    redistributed: str | None = Field(description="DLORA, as a decimal number.")
    commit_deadline_utc: str | None
    reveal_deadline_utc: str | None
    report_deadline_utc: str | None
    dispute_deadline_utc: str | None
    appeal_deadline_utc: str | None
    error: str | None
    created_utc: str
    updated_utc: str
    settled_utc: str | None


class ChainRoundPage(_Out):
    items: list[ChainRoundRow] = Field(description="Newest first.")
    total: int
    settled: int = Field(description="How many of all these rounds are settled.")
    cursor: int
    limit: int
    next_cursor: int | None = Field(description="Pass as `cursor` for the next page; null at end.")
    runs: list[ChainRun] = Field(description="The runs whose rounds are settled.")


class ChainClientRow(_Out):
    client_id: str
    address: str | None = Field(description="Its wallet for this run.")
    verdict: Verdict
    state: ChainClientState = Field(
        description="waiting: has not committed yet. missing: committed and did not reveal in time."
        " absent: took no part, for example because it was slashed before."
    )
    reported: bool = Field(description="The report on this round names it.")
    appealed: bool = Field(description="It appealed against the report.")
    judged_sha256: str | None = Field(description="Hash of the file that the firewall judged.")
    revealed_sha256: str | None = Field(description="Hash that the client revealed on the chain.")
    artifact_uri: str | None = Field(description="Where the client says its file is.")
    commit_tx: str | None
    reveal_tx: str | None
    lost: str | None = Field(description="Stake taken from it in this round, in DLORA.")
    gained: str | None = Field(description="Its share of slashed stake in this round, in DLORA.")
    stake_before: str | None = Field(
        description="DLORA staked before the round was settled; null for a client without a wallet."
    )
    stake_after: str | None = Field(
        description="DLORA staked when the round was closed; null while it is open."
    )


class ChainEvidence(_Out):
    table: str = Field(description="Canonical JSON of the round's verdict table, byte for byte.")
    table_hash: str = Field(description="keccak256 of `table`, 0x and 64 hex characters.")
    reported_hash: str | None = Field(
        description="metricsHash of the report on the chain; null when nobody was reported."
    )
    sealed_hash: str | None = Field(
        description="Hash that was written to the chain for good when the round was judged "
        "(ADR-028); null before that, and for contracts that have no place for it."
    )


class ChainEventRow(_Out):
    name: str
    contract: str
    at_utc: str = Field(description="Time of its block, by the chain's clock.")
    block_number: int
    tx_hash: str
    client_id: str | None = Field(description="The client it is about, if it is about one.")
    args: dict[str, Any] = Field(description="The event's fields; numbers as text.")


class ChainStepRow(_Out):
    id: int = Field(description="For `delora-bridge replace --step`.")
    step: str
    client_id: str | None
    status: ChainStepStatus
    attempts: int = Field(description="Failed attempts so far.")
    error: str | None
    tx_hash: str | None
    sent_utc: str | None
    gas_used: int | None


class ChainVote(_Out):
    validator: str = Field(description="The name the operator gave.")
    address: str
    agrees: bool
    note: str = Field(description="Why it did not agree.")
    voted_utc: str


class ChainVotes(_Out):
    """Validators who judged the round again before it may be reported (ADR-026)."""

    needed: int
    open: bool = Field(description="The report still waits for signatures.")
    items: list[ChainVote]


class ChainRoundDetail(ChainRoundRow):
    own_wallets: bool = Field(
        description="The nodes hold their keys and sign themselves (ADR-025)."
    )
    votes: ChainVotes | None = Field(
        description="Null without a council of validators, or when nobody was Blocked."
    )
    merged_uri: str | None = Field(description="Address of the merged model on the chain.")
    evidence: ChainEvidence
    client_rows: list[ChainClientRow]
    events: list[ChainEventRow] = Field(description="In the order of the chain.")
    steps: list[ChainStepRow] = Field(
        description="The bridge's transactions for this round and, until it is settled, those of the"
        " run that failed."
    )


class StakeChange(_Out):
    client_id: str | None = Field(description="Null for an address that no run here uses.")
    address: str
    before: str = Field(description="DLORA staked before the slash.")
    after: str = Field(description="DLORA staked after it.")


class ChainSlash(_Out):
    run_id: str | None
    round_id: str | None
    number: int
    at_utc: str
    block_number: int
    tx_hash: str
    confiscated: str
    burned: str
    redistributed: str
    attackers: list[StakeChange]
    honest: list[StakeChange] = Field(description="Clients that got a share.")


class ChainSlashes(_Out):
    items: list[ChainSlash] = Field(description="Newest first.")
    confiscated: str = Field(description="Sum over `items`, in DLORA.")
    burned: str
    redistributed: str
