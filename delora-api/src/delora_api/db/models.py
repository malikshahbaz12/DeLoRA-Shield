"""Tables (I-27). Revisions live in ``migrations/versions``; change a model only with a migration.

* ``jobs``, ``job_events``, ``workers``: the DB-backed job queue (delora_worker).
* ``scenarios``, ``nodes``, ``sessions``, ``session_rounds``: the Simulation Studio (I-28..I-31).
  A node's designated role lives here only (scope lock 6: never passed to delora_engine).
* ``users``, ``user_actions``: accounts and the user action audit (I-33).
* ``live_runs``, ``live_nodes``, ``live_updates``: nodes on other computers (ADR-023).
* ``chain_*`` and ``bridge_events``: what the bridge does on a chain and what the chain says
  (FR-11, ADR-020). Written by delora_bridge only; no key is ever stored.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from delora_api.db.coltypes import UtcDateTime
from delora_api.db.engine import utcnow


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dt.datetime: UtcDateTime(),
        dict[str, Any]: JSON,
        list[Any]: JSON,
    }


# ---------------------------------------------------------------- job queue


class Job(Base):
    """A queued unit of work (kind ``lab`` since I-27; ``studio`` from I-28)."""

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    # Non-null while the job holds its kind's single slot (queued or running); a unique index
    # makes "one lab job at a time" hold across API processes, not just inside one.
    slot: Mapped[str | None] = mapped_column(String(32), unique=True)
    request: Mapped[dict[str, Any]] = mapped_column(JSON)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    step: Mapped[str | None] = mapped_column(String(32))
    experiment_id: Mapped[str | None] = mapped_column(String(128))
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    claimed_by: Mapped[str | None] = mapped_column(String(64))
    claim_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    started_utc: Mapped[dt.datetime | None]
    heartbeat_utc: Mapped[dt.datetime | None]
    finished_utc: Mapped[dt.datetime | None]

    __table_args__ = (Index("ix_jobs_status_created", "status", "created_utc"),)


class JobEvent(Base):
    """An event a job produced, in order. The API relays new rows to the WebSocket."""

    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    ts: Mapped[dt.datetime] = mapped_column(default=utcnow)
    type: Mapped[str] = mapped_column(String(64))
    experiment: Mapped[str | None] = mapped_column(String(128))
    round: Mapped[str | None] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class WorkerRecord(Base):
    """A worker process and its heartbeat (readiness and the console's "no worker" notice)."""

    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255))
    pid: Mapped[int] = mapped_column(Integer)
    concurrency: Mapped[int] = mapped_column(Integer)
    started_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    heartbeat_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    stopped_utc: Mapped[dt.datetime | None]


# ---------------------------------------------------------------- simulation studio


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String(16))
    seed: Mapped[int] = mapped_column(Integer)
    rounds: Mapped[int] = mapped_column(Integer)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    updated_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Node(Base):
    """A simulated participant. ``designated_role`` is the ground truth the user assigned."""

    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(String(64))
    designated_role: Mapped[str] = mapped_column(String(16))
    join_round: Mapped[int] = mapped_column(Integer, default=0)
    leave_round: Mapped[int | None] = mapped_column(Integer)
    profile: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (UniqueConstraint("scenario_id", "node_id", name="uq_nodes_scenario_node"),)


class StudioSession(Base):
    """A run of a scenario. ``snapshot`` is the frozen scenario and roster it started from."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scenario_id: Mapped[str | None] = mapped_column(
        ForeignKey("scenarios.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON)
    current_round: Mapped[int] = mapped_column(Integer, default=0)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    updated_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Comparison(Base):
    """An aggregator comparison (I-32): one frozen scenario snapshot run as several sessions
    (arms) that differ only in how updates are aggregated. Each arm's session carries
    ``snapshot.comparison = {"id", "arm"}`` and the same scenario, roster and seed."""

    __tablename__ = "comparisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scenario_id: Mapped[str | None] = mapped_column(
        ForeignKey("scenarios.id", ondelete="SET NULL"), index=True
    )
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON)
    #: [{"arm": ..., "session_id": ...}] in display order
    arms: Mapped[list[Any]] = mapped_column(JSON)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)


class SessionRound(Base):
    """One round of a session: the roster used (with designated roles: studio DB only) and the
    firewall's verdicts read back from the run's artifacts."""

    __tablename__ = "session_rounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    round_index: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    experiment_id: Mapped[str | None] = mapped_column(String(128))
    roster: Mapped[list[Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    wall_ms: Mapped[float | None] = mapped_column(Float)
    started_utc: Mapped[dt.datetime | None]
    finished_utc: Mapped[dt.datetime | None]

    __table_args__ = (UniqueConstraint("session_id", "round_index", name="uq_session_round"),)


# ---------------------------------------------------------------- live runs (ADR-023)


class LiveRun(Base):
    """A run whose updates are sent by programs on other computers. Its files are
    ``runs/live/<id>/round-NNN``; here is only what is not yet, or never, in them."""

    __tablename__ = "live_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    model: Mapped[str] = mapped_column(String(32))
    #: preparing | open | judging | finished | stopped | failed
    status: Mapped[str] = mapped_column(String(16))
    policy_file: Mapped[str] = mapped_column(String(128))
    rounds: Mapped[int] = mapped_column(Integer)
    current_round: Mapped[int] = mapped_column(Integer, default=0)
    #: a round is not judged with fewer updates; never below the policy's stage1.min_clients
    min_nodes: Mapped[int] = mapped_column(Integer)
    close_when_all_sent: Mapped[bool] = mapped_column(Boolean, default=True)
    #: ADR-025: the nodes hold their wallets, commit and reveal themselves
    own_wallets: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: the contracts of such a run, and the two windows of its rounds
    deployment_id: Mapped[str | None] = mapped_column(String(64))
    commit_seconds: Mapped[int | None] = mapped_column(Integer)
    reveal_seconds: Mapped[int | None] = mapped_column(Integer)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    updated_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)


class LiveNode(Base):
    """A participant of a live run. Only the sha256 of its key is kept."""

    __tablename__ = "live_nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("live_runs.id", ondelete="CASCADE"), index=True)
    node_id: Mapped[str] = mapped_column(String(64))
    key_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    last_seen_utc: Mapped[dt.datetime | None]
    revoked_utc: Mapped[dt.datetime | None]
    #: the owner's wallet, proven by a signature and never changed (ADR-025)
    address: Mapped[str | None] = mapped_column(String(42))
    address_utc: Mapped[dt.datetime | None]

    __table_args__ = (
        UniqueConstraint("run_id", "node_id", name="uq_live_nodes_run_node"),
        UniqueConstraint("run_id", "address", name="uq_live_nodes_run_address"),
    )


class LiveUpdate(Base):
    """One update that arrived. The unique constraint is what makes a second one impossible."""

    __tablename__ = "live_updates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("live_runs.id", ondelete="CASCADE"), index=True)
    round_index: Mapped[int] = mapped_column(Integer)
    node_id: Mapped[str] = mapped_column(String(64))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    n_samples: Mapped[int] = mapped_column(Integer)
    seconds: Mapped[float | None] = mapped_column(Float)
    received_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (
        UniqueConstraint("run_id", "round_index", "node_id", name="uq_live_updates_node_round"),
    )


# ---------------------------------------------------------------- the chain (FR-11, ADR-020)


class ChainDeployment(Base):
    """One set of contracts on one chain. A local chain is a new one at every start, with the same
    number and the same addresses each time; its first block tells them apart (``id``)."""

    __tablename__ = "chain_deployments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chain_id: Mapped[int] = mapped_column(BigInteger)
    genesis_hash: Mapped[str] = mapped_column(String(66))
    #: name -> address, as the deploy script wrote them
    contracts: Mapped[dict[str, Any]] = mapped_column(JSON)
    roles: Mapped[dict[str, Any]] = mapped_column(JSON)
    #: read from the contracts: minimum stake, participants per round, the three windows
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON)
    first_block: Mapped[int] = mapped_column(BigInteger, default=0)
    #: events up to this block are in ``chain_events``
    indexed_block: Mapped[int | None] = mapped_column(BigInteger)
    first_seen_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    last_seen_utc: Mapped[dt.datetime] = mapped_column(default=utcnow, index=True)


class ChainBridge(Base):
    """A bridge process and its heartbeat. ``slot`` is held by the one that works: two bridges
    with the same keys would take each other's nonces."""

    __tablename__ = "chain_bridges"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slot: Mapped[str | None] = mapped_column(String(16), unique=True)
    hostname: Mapped[str] = mapped_column(String(255))
    pid: Mapped[int] = mapped_column(Integer)
    deployment_id: Mapped[str | None] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="SET NULL")
    )
    #: starting | running | chain_down | stopped
    state: Mapped[str] = mapped_column(String(16))
    message: Mapped[str | None] = mapped_column(Text)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON)
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    #: the chain's clock minus this computer's; a local chain can be moved forward
    clock_offset_s: Mapped[float | None] = mapped_column(Float)
    started_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    heartbeat_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    stopped_utc: Mapped[dt.datetime | None]


class ChainAttachment(Base):
    """A run whose finished rounds the bridge settles on this deployment."""

    __tablename__ = "chain_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deployment_id: Mapped[str] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str] = mapped_column(String(128))
    #: cli | auto | off (detached by hand: not attached again by itself)
    source: Mapped[str] = mapped_column(String(8))
    #: rounds before this one are left out (an attached run that had begun before)
    first_round: Mapped[str | None] = mapped_column(String(32))
    #: why the run does not move on, when it is not a step that failed
    problem: Mapped[str | None] = mapped_column(Text)
    attached_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (UniqueConstraint("deployment_id", "run_id", name="uq_chain_attachments_run"),)


class ChainWallet(Base):
    """The address of a client of a run. Its key is derived when it is needed, never stored; in a
    run with ``own_wallets`` the owner of the node has it."""

    __tablename__ = "chain_wallets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deployment_id: Mapped[str] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str] = mapped_column(String(128))
    client_id: Mapped[str] = mapped_column(String(128))
    address: Mapped[str] = mapped_column(String(42))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (
        UniqueConstraint("deployment_id", "run_id", "client_id", name="uq_chain_wallets_client"),
        UniqueConstraint("deployment_id", "run_id", "address", name="uq_chain_wallets_address"),
    )


class ChainRound(Base):
    """A finished round and where its settlement stands. ``status``, ``outcome`` and ``error`` are
    the bridge's; ``phase``, the deadlines and the report come from confirmed events only."""

    __tablename__ = "chain_rounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deployment_id: Mapped[str] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str] = mapped_column(String(128))
    round_id: Mapped[str] = mapped_column(String(32))
    #: what the round is called on the chain; finds it again when this database is lost
    model_version: Mapped[str] = mapped_column(String(255))
    chain_round_id: Mapped[int | None] = mapped_column(BigInteger)
    #: queued | open | settled | failed
    status: Mapped[str] = mapped_column(String(16), index=True)
    #: commit | reveal | verifying | finalized; null before the round is on the chain
    phase: Mapped[str | None] = mapped_column(String(16))
    #: clean | slashed | cancelled | expired | refused (by the validators, ADR-026)
    outcome: Mapped[str | None] = mapped_column(String(16))
    #: the canonical verdict table and its keccak256 (ADR-020 A3)
    verdict_table: Mapped[str] = mapped_column(Text)
    table_hash: Mapped[str] = mapped_column(String(66))
    #: the hash that the reporter put on the chain; null for a round without a report
    report_hash: Mapped[str | None] = mapped_column(String(66))
    #: proposed | appealed | executed | cancelled
    report_status: Mapped[str | None] = mapped_column(String(16))
    merged_uri: Mapped[str | None] = mapped_column(Text)
    commit_deadline_utc: Mapped[dt.datetime | None]
    reveal_deadline_utc: Mapped[dt.datetime | None]
    report_deadline_utc: Mapped[dt.datetime | None]
    dispute_deadline_utc: Mapped[dt.datetime | None]
    appeal_deadline_utc: Mapped[dt.datetime | None]
    #: wei, as text: more digits than a number in JSON can hold
    burned: Mapped[str | None] = mapped_column(String(80))
    redistributed: Mapped[str | None] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(Text)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    updated_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    settled_utc: Mapped[dt.datetime | None]

    __table_args__ = (
        UniqueConstraint("deployment_id", "run_id", "round_id", name="uq_chain_rounds_round"),
        UniqueConstraint("deployment_id", "chain_round_id", name="uq_chain_rounds_number"),
    )


class ChainStep(Base):
    """One transaction the bridge owes. The unique key is what makes a second one impossible; the
    transaction's hash is written before it is sent, so a crash leaves something to look for."""

    __tablename__ = "chain_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deployment_id: Mapped[str] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str] = mapped_column(String(128))
    #: "" for a step of the whole run (a client's stake)
    round_id: Mapped[str] = mapped_column(String(32), default="")
    step: Mapped[str] = mapped_column(String(24))
    #: "" for a step that no client signs or is the subject of
    client_id: Mapped[str] = mapped_column(String(128), default="")
    #: pending | sent | confirmed | failed
    status: Mapped[str] = mapped_column(String(16), index=True)
    signer: Mapped[str | None] = mapped_column(String(42))
    nonce: Mapped[int | None] = mapped_column(BigInteger)
    tx_hash: Mapped[str | None] = mapped_column(String(66))
    #: hashes of the same transaction with a lower fee; any of them may be the one that is mined
    earlier_tx: Mapped[list[Any]] = mapped_column(JSON, default=list)
    max_fee_wei: Mapped[int | None] = mapped_column(BigInteger)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    next_try_utc: Mapped[dt.datetime | None]
    sent_utc: Mapped[dt.datetime | None]
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    gas_used: Mapped[int | None] = mapped_column(BigInteger)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    updated_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (
        UniqueConstraint(
            "deployment_id", "run_id", "round_id", "step", "client_id", name="uq_chain_steps_step"
        ),
    )


class ChainEvent(Base):
    """An event of the contracts, written once it has the configured confirmations."""

    __tablename__ = "chain_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deployment_id: Mapped[str] = mapped_column(
        ForeignKey("chain_deployments.id", ondelete="CASCADE")
    )
    chain_id: Mapped[int] = mapped_column(BigInteger)
    block_number: Mapped[int] = mapped_column(BigInteger)
    #: looked at again while the block is young: another hash means the chain took it back
    block_hash: Mapped[str] = mapped_column(String(66))
    block_time_utc: Mapped[dt.datetime]
    tx_hash: Mapped[str] = mapped_column(String(66))
    log_index: Mapped[int] = mapped_column(Integer)
    contract: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(64))
    #: numbers as text (uint256)
    args: Mapped[dict[str, Any]] = mapped_column(JSON)
    chain_round_id: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("deployment_id", "tx_hash", "log_index", name="uq_chain_events_log"),
        Index("ix_chain_events_round", "deployment_id", "chain_round_id"),
        Index("ix_chain_events_block", "deployment_id", "block_number", "log_index"),
    )


class ChainFile(Base):
    """Where a revealed file can be fetched (P5-16). ``uri`` is ``sha256:<hash>`` for a file that
    stays here and ``ipfs://<CID>`` for one that was uploaded."""

    __tablename__ = "chain_files"

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    store: Mapped[str] = mapped_column(String(16), primary_key=True)
    uri: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    stored_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)


class BridgeEvent(Base):
    """An event of the bridge, in order. The API relays new rows to the WebSocket."""

    __tablename__ = "bridge_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[dt.datetime] = mapped_column(default=utcnow)
    type: Mapped[str] = mapped_column(String(64))
    experiment: Mapped[str | None] = mapped_column(String(128))
    round: Mapped[str | None] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


# ---------------------------------------------------------------- validators (ADR-026)


class Validator(Base):
    """Somebody who judges a round again before a report. Only the sha256 of the key is kept."""

    __tablename__ = "validators"

    address: Mapped[str] = mapped_column(String(42), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    key_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    last_seen_utc: Mapped[dt.datetime | None]
    revoked_utc: Mapped[dt.datetime | None]


class ReportCase(Base):
    """A report that waits for the validators' signatures. Written by the bridge."""

    __tablename__ = "report_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chain_round: Mapped[int] = mapped_column(ForeignKey("chain_rounds.id", ondelete="CASCADE"))
    chain_id: Mapped[int] = mapped_column(BigInteger)
    council: Mapped[str] = mapped_column(String(42))
    #: the four things that are signed
    number: Mapped[int] = mapped_column(BigInteger)
    metrics_hash: Mapped[str] = mapped_column(String(66))
    nodes: Mapped[list[Any]] = mapped_column(JSON)
    uri: Mapped[str] = mapped_column(Text)
    needed: Mapped[int] = mapped_column(Integer)
    open: Mapped[bool] = mapped_column(Boolean, default=True)
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (UniqueConstraint("chain_round", name="uq_report_cases_round"),)


class ReportVote(Base):
    __tablename__ = "report_votes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("report_cases.id", ondelete="CASCADE"))
    validator: Mapped[str] = mapped_column(ForeignKey("validators.address", ondelete="CASCADE"))
    agrees: Mapped[bool] = mapped_column(Boolean)
    signature: Mapped[str | None] = mapped_column(String(132))
    note: Mapped[str] = mapped_column(Text, default="")
    voted_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)

    __table_args__ = (UniqueConstraint("case_id", "validator", name="uq_report_votes_once"),)


# ---------------------------------------------------------------- accounts


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[dt.datetime | None]
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    last_login_utc: Mapped[dt.datetime | None]
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    #: ADR-027, masked (``auth.totp.seal``); ``pending`` until the first code was entered
    totp_secret: Mapped[str | None] = mapped_column(String(128))
    totp_pending: Mapped[str | None] = mapped_column(String(128))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    recovery_codes: Mapped[list[Any] | None] = mapped_column(JSON)


class UserAction(Base):
    __tablename__ = "user_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    ts: Mapped[dt.datetime] = mapped_column(default=utcnow, index=True)
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str | None] = mapped_column(String(255))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))  # I-33


class AuthSession(Base):
    """A signed-in browser (I-33, server mode). ``id`` is the HMAC of the cookie value, so a copy
    of the database does not hold usable session cookies. Idle expiry is ``last_seen_utc`` plus
    ``SESSION_IDLE_S``; logout and a password or role change delete the rows."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_utc: Mapped[dt.datetime] = mapped_column(default=utcnow)
    last_seen_utc: Mapped[dt.datetime] = mapped_column(default=utcnow, index=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
