"""Tables (I-27). Revisions live in ``migrations/versions``; change a model only with a migration.

* ``jobs``, ``job_events``, ``workers``: the DB-backed job queue (delora_worker).
* ``scenarios``, ``nodes``, ``sessions``, ``session_rounds``: the Simulation Studio (I-28..I-31).
  A node's designated role lives here only (scope lock 6: never passed to delora_engine).
* ``users``, ``user_actions``: accounts and the user action audit (I-33).
* ``live_runs``, ``live_nodes``, ``live_updates``: nodes on other computers (ADR-023).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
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

    __table_args__ = (UniqueConstraint("run_id", "node_id", name="uq_live_nodes_run_node"),)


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
