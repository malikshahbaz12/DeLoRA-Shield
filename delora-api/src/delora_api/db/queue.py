"""The DB-backed job queue (I-27), shared by the API (enqueue, cancel, retry, read, relay events)
and delora_worker (claim, heartbeat, progress, finish).

Statuses: ``queued`` -> ``running`` -> ``succeeded`` | ``failed`` | ``cancelled``; a running job
whose heartbeat is older than ``stale_s`` becomes ``interrupted`` and can be retried (back to
``queued``). A job holds a slot (``jobs.slot``, unique) while queued or running: by default its
kind (one lab job at a time); a Studio job holds ``studio:<session id>`` (one per session, I-29).

Claiming: PostgreSQL locks the oldest queued row with ``FOR UPDATE SKIP LOCKED``; SQLite runs one
conditional ``UPDATE ... WHERE id = (oldest queued) AND status = 'queued'`` with a fresh claim
token and checks that exactly that token won. Either way two workers never claim the same job.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from delora_api.db.engine import Database, utcnow
from delora_api.db.models import Job, JobEvent, WorkerRecord

ACTIVE = ("queued", "running")
TERMINAL = ("succeeded", "failed", "cancelled")
RETRYABLE = ("interrupted",)
HEARTBEAT_S = 5.0
STALE_S = 30.0
#: Every kind of job there is; delora_worker has a handler for each.
KINDS = ("lab", "live", "probe", "studio")


class SlotBusyError(Exception):
    """The kind's single slot is held; ``job_id`` names the holder."""

    def __init__(self, job_id: str) -> None:
        super().__init__(job_id)
        self.job_id = job_id


@dataclass(frozen=True)
class ClaimedJob:
    id: str
    kind: str
    request: dict[str, Any]
    attempt: int


def slot_holder(s: Session, kind: str) -> str | None:
    return s.execute(select(Job.id).where(Job.slot == kind)).scalar_one_or_none()


def enqueue(
    db: Database, job_id: str, kind: str, request: dict[str, Any], *, slot: str | None = None
) -> Job:
    """Insert a queued job holding ``slot`` (default: ``kind``), or raise SlotBusyError naming
    the holder. The slot is kept in ``request["_slot"]`` so a retry takes the same one."""
    try:
        with db.session() as s:
            return enqueue_in(s, job_id, kind, request, slot=slot)
    except IntegrityError:
        # Another process took the slot between our check and insert (unique index on slot).
        with db.session() as s:
            raise SlotBusyError(slot_holder(s, slot or kind) or "unknown") from None


def enqueue_in(
    s: Session, job_id: str, kind: str, request: dict[str, Any], *, slot: str | None = None
) -> Job:
    """The same as a part of the caller's transaction: a worker sees the job at the moment in which
    everything else that was changed there can be seen. Two callers at once: IntegrityError."""
    slot = slot or kind
    if slot != kind:
        request = {**request, "_slot": slot}
    holder = slot_holder(s, slot)
    if holder is not None:
        raise SlotBusyError(holder)
    job = Job(
        id=job_id,
        kind=kind,
        status="queued",
        slot=slot,
        request=request,
        progress=0.0,
        attempt=1,
        cancel_requested=False,
        created_utc=utcnow(),
    )
    s.add(job)
    s.flush()
    return job


def job_slot(job: Job) -> str:
    return str((job.request or {}).get("_slot") or job.kind)


def claim_next(db: Database, worker_id: str, kinds: Sequence[str]) -> ClaimedJob | None:
    """Claim the oldest queued job of ``kinds`` for ``worker_id``, or return None."""
    now = utcnow()
    with db.session() as s:
        if db.dialect == "postgresql":
            job = s.execute(
                select(Job)
                .where(Job.status == "queued", Job.kind.in_(kinds))
                .order_by(Job.created_utc, Job.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).scalar_one_or_none()
            if job is None:
                return None
            job.status, job.claimed_by = "running", worker_id
            job.started_utc = job.heartbeat_utc = now
            return ClaimedJob(job.id, job.kind, dict(job.request), job.attempt)
        token = uuid.uuid4().hex
        oldest = (
            select(Job.id)
            .where(Job.status == "queued", Job.kind.in_(kinds))
            .order_by(Job.created_utc, Job.id)
            .limit(1)
            .scalar_subquery()
        )
        res = s.execute(
            update(Job)
            .where(Job.id == oldest, Job.status == "queued")
            .values(
                status="running",
                claimed_by=worker_id,
                claim_token=token,
                started_utc=now,
                heartbeat_utc=now,
            )
            .execution_options(synchronize_session=False)
        )
        if res.rowcount != 1:  # type: ignore[attr-defined]
            return None
        job = s.execute(select(Job).where(Job.claim_token == token)).scalar_one()
        return ClaimedJob(job.id, job.kind, dict(job.request), job.attempt)


def add_event(
    s: Session,
    job_id: str,
    type_: str,
    *,
    experiment: str | None = None,
    round_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    s.add(
        JobEvent(
            job_id=job_id,
            ts=utcnow(),
            type=type_,
            experiment=experiment,
            round=round_id,
            payload=payload or {},
        )
    )


def _held(s: Session, job_id: str) -> Job | None:
    """The job as it is now, kept for this transaction: who wants to change it at the same moment
    waits, and then sees what was stored here. It has to come first (SQLite keeps nothing for
    somebody who has only read)."""
    keep = update(Job).where(Job.id == job_id).values(status=Job.status)
    s.execute(keep.execution_options(synchronize_session=False))
    return s.get(Job, job_id)


def finished_payload(job: Job) -> dict[str, Any]:
    return {
        "job_id": job.id,
        "status": job.status,
        "summary": job.summary,
        "error": job.error,
        "experiment_id": job.experiment_id,
    }


def finish(
    db: Database,
    job_id: str,
    status: str,
    *,
    summary: dict[str, Any] | None = None,
    error: str | None = None,
    experiment_id: str | None = None,
    keep_experiment: bool = True,
) -> bool:
    """Move a job to a final status, free its slot and record ``lab.job.finished`` for the API
    to relay. Returns False (and changes nothing) when the job is already final, e.g. cancelled
    while its process was finishing."""
    with db.session() as s:
        job = _held(s, job_id)
        if job is None or job.status in TERMINAL:
            return False
        job.summary = summary if summary is not None else job.summary
        job.error = error
        if status == "succeeded":
            job.progress = 1.0
        if not keep_experiment:
            job.experiment_id = None
        elif experiment_id is not None:
            job.experiment_id = experiment_id
        _end(s, job, status)
        return True


def _end(s: Session, job: Job, status: str) -> None:
    job.status = status
    job.slot = None
    job.finished_utc = utcnow()
    add_event(
        s,
        job.id,
        f"{job.kind}.job.finished",
        experiment=job.experiment_id,
        payload=finished_payload(job),
    )


def request_cancel(db: Database, job_id: str) -> str | None:
    """Mark a job cancelled. Returns the status it had (None if unknown). A queued or interrupted
    job is finished here; a running one is finished by its worker, which stops the process."""
    with db.session() as s:
        job = _held(s, job_id)
        if job is None:
            return None
        before = job.status
        if before in TERMINAL:
            return before
        job.cancel_requested = True
        if before == "running":
            job.status = "cancelled"
            job.slot = None
            job.finished_utc = utcnow()
        else:  # in the same step, or a worker could begin with it in between
            job.error = job.experiment_id = None
            _end(s, job, "cancelled")
        return before


def cancel_queued_in(s: Session, job_id: str) -> bool:
    """Call off a job that no worker has taken yet, as a part of the caller's transaction. False
    when one has: that worker then asks what the caller has stored."""
    job = _held(s, job_id)
    if job is None or job.status != "queued":
        return False
    job.cancel_requested = True
    _end(s, job, "cancelled")
    return True


def cancelled_cleanup_done(db: Database, job_id: str) -> None:
    """The worker stopped a cancelled job and removed its partial output: record
    ``lab.job.finished`` (status cancelled, no experiment)."""
    with db.session() as s:
        job = s.get(Job, job_id)
        if job is None:
            return
        job.experiment_id = None
        job.slot = None
        add_event(s, job_id, f"{job.kind}.job.finished", payload=finished_payload(job))


def retry(db: Database, job_id: str) -> None:
    """Re-queue an interrupted job (attempt + 1). Raises SlotBusyError if the slot is taken,
    ValueError if the job is not interrupted, KeyError if unknown."""
    try:
        with db.session() as s:
            job = _held(s, job_id)
            if job is None:
                raise KeyError(job_id)
            if job.status not in RETRYABLE:
                raise ValueError(job.status)
            slot = job_slot(job)
            holder = slot_holder(s, slot)
            if holder is not None and holder != job_id:
                raise SlotBusyError(holder)
            job.status = "queued"
            job.slot = slot
            job.attempt += 1
            job.progress, job.step, job.error = 0.0, None, None
            job.summary, job.experiment_id = None, None
            job.claimed_by = job.claim_token = None
            job.cancel_requested = False
            job.started_utc = job.heartbeat_utc = job.finished_utc = None
    except IntegrityError:
        with db.session() as s:
            j = s.get(Job, job_id)
            raise SlotBusyError(slot_holder(s, job_slot(j) if j else "lab") or "unknown") from None


def mark_stale(db: Database, stale_s: float = STALE_S) -> list[str]:
    """Running jobs whose heartbeat is older than ``stale_s`` become ``interrupted`` (their
    worker died) and free their slot; retry takes it again. Returns their ids."""
    cutoff = utcnow() - dt.timedelta(seconds=stale_s)
    with db.reading() as s:
        ids = list(
            s.execute(
                select(Job.id).where(Job.status == "running", Job.heartbeat_utc < cutoff)
            ).scalars()
        )
    for jid in ids:
        interrupt(db, jid, f"worker heartbeat lost for more than {stale_s:.0f} s")
    return ids


def cancel_requested(db: Database, job_id: str) -> bool:
    with db.session() as s:
        return bool(
            s.execute(select(Job.cancel_requested).where(Job.id == job_id)).scalar_one_or_none()
        )


def emit(
    db: Database,
    job_id: str,
    type_: str,
    *,
    experiment: str | None = None,
    round_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Record one event for the API to relay (worker side)."""
    with db.session() as s:
        add_event(s, job_id, type_, experiment=experiment, round_id=round_id, payload=payload)


def job_status(db: Database, job_id: str) -> str | None:
    with db.session() as s:
        return s.execute(select(Job.status).where(Job.id == job_id)).scalar_one_or_none()


def has_finished_event(db: Database, job_id: str, after_id: int) -> bool:
    with db.session() as s:
        return (
            s.execute(
                select(JobEvent.id)
                .where(
                    JobEvent.job_id == job_id,
                    JobEvent.id > after_id,
                    JobEvent.type.like("%.job.finished"),
                )
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )


def interrupt(db: Database, job_id: str, reason: str) -> None:
    """Mark a running job interrupted (retryable) and record ``lab.job.finished``."""
    with db.session() as s:
        job = _held(s, job_id)
        if job is None or job.status != "running":
            return
        job.error = reason
        job.experiment_id = None
        _end(s, job, "interrupted")


def heartbeat(db: Database, worker_id: str, job_ids: Sequence[str]) -> None:
    now = utcnow()
    with db.session() as s:
        s.execute(
            update(WorkerRecord).where(WorkerRecord.id == worker_id).values(heartbeat_utc=now)
        )
        if job_ids:
            s.execute(
                update(Job)
                .where(Job.id.in_(job_ids), Job.status == "running")
                .values(heartbeat_utc=now)
            )


def live_workers(db: Database, stale_s: float = STALE_S) -> int:
    cutoff = utcnow() - dt.timedelta(seconds=stale_s)
    with db.session() as s:
        return int(
            s.execute(
                select(func.count())
                .select_from(WorkerRecord)
                .where(WorkerRecord.stopped_utc.is_(None), WorkerRecord.heartbeat_utc >= cutoff)
            ).scalar_one()
        )


def events_after(db: Database, after_id: int, limit: int = 500) -> list[JobEvent]:
    with db.reading() as s:
        return list(
            s.execute(
                select(JobEvent).where(JobEvent.id > after_id).order_by(JobEvent.id).limit(limit)
            ).scalars()
        )


def last_event_id(db: Database) -> int:
    with db.session() as s:
        return int(s.execute(select(func.coalesce(func.max(JobEvent.id), 0))).scalar_one())
