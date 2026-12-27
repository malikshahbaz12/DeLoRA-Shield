"""Detection Lab jobs (IF-API-14) on the DB-backed queue (I-27).

The API validates and enqueues; ``delora_worker`` claims the job and runs it in a child process
(``python -m delora_api.lab.worker``). The public behaviour is unchanged from I-15: one lab job
at a time (a second POST is 409 naming the first), the same job fields, the same events
(``lab.job.progress``, round events, ``lab.job.finished``), and cancel leaves no partial round.
New since I-27: jobs survive API restarts, a job whose worker died becomes ``interrupted`` and
can be retried, and job state lives in the database (``DATABASE_URL``).

Events reach the WebSocket through the database: the worker writes ``job_events`` rows and
``relay()`` publishes new rows in order, refreshing the run index first so a client that
refetches on an event sees the change.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import Row, select

from delora_api.db import Database, migrate
from delora_api.db import queue as q
from delora_api.db.coltypes import iso
from delora_api.db.models import Job
from delora_api.events.broadcaster import PUBLIC_TYPES, Broadcaster
from delora_api.hostcheck import require_live_model
from delora_api.lab import paths
from delora_api.lab.models import LabJob, LabJobList, LabJobRequest
from delora_api.problems import ProblemError
from delora_api.readers import log_tail
from delora_api.settings import Settings
from delora_common.logging_utils import get_logger

KIND = "lab"
LOG_TAIL = 200
CANCEL_WAIT_S = 15.0
#: what ``_to_model`` shows of a job
_SHOWN = (
    Job.id,
    Job.request,
    Job.status,
    Job.progress,
    Job.step,
    Job.experiment_id,
    Job.created_utc,
    Job.finished_utc,
    Job.error,
    Job.summary,
    Job.attempt,
)
log = get_logger("api.lab")


def _tail(folder: Path) -> list[str]:
    return log_tail(folder / "log.txt", LOG_TAIL)


def _busy(job_id: str) -> ProblemError:
    return ProblemError(409, "lab-busy", f"a lab run is already in progress: job '{job_id}'")


class LabManager:
    def __init__(
        self,
        settings: Settings,
        events: Broadcaster,
        on_runs_changed: Callable[[], None] | None = None,
        db: Database | None = None,
    ) -> None:
        self.settings = settings
        self.events = events
        self._on_runs_changed = on_runs_changed or (lambda: None)
        self.db = db or Database(settings.DATABASE_URL)
        self._ready = False
        self._ready_lock = threading.Lock()
        #: job -> its row and its model, as they were in the last list
        self._listed: dict[str, tuple[Row[Any], LabJob]] = {}

    # ------------------------------------------------------------- database
    @property
    def ready(self) -> bool:
        """``ensure_ready`` has been through once; it has nothing more to do."""
        return self._ready

    def ensure_ready(self) -> None:
        """Apply migrations in local mode (once); in server mode refuse an old schema."""
        if self._ready:
            return
        with self._ready_lock:
            if self._ready:
                return
            if self.settings.MODE == "local":
                migrate.upgrade(self.db.url)
            elif not migrate.is_current(self.db.url):
                raise ProblemError(
                    503,
                    "schema-outdated",
                    "the database schema is not current: run `python -m delora_api db upgrade`",
                )
            self._ready = True

    # ------------------------------------------------------------- reads
    def _to_model(self, job: Job | Row[Any], logs: Path | None = None) -> LabJob:
        folder = paths.job_dir(self.settings, job.id) if logs is None else logs / job.id
        return LabJob(
            id=job.id,
            request=LabJobRequest.model_validate(job.request),
            status=job.status,  # type: ignore[arg-type]
            progress=job.progress,
            step=job.step,
            log_tail=_tail(folder),
            experiment_id=job.experiment_id,
            created_utc=iso(job.created_utc) or "",
            finished_utc=iso(job.finished_utc),
            error=job.error,
            summary=job.summary,
            attempt=job.attempt,
        )

    def get(self, job_id: str) -> LabJob:
        self.ensure_ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            job = s.get(Job, job_id)
            if job is None or job.kind != KIND:
                raise ProblemError(404, "unknown-job", f"no lab job '{job_id[:64]}'")
            return self._to_model(job)

    def list_jobs(self) -> LabJobList:
        """All of them, the newest first. A job whose row and log are the same as in the last list
        is not put together again: nearly all of them ended long ago."""
        self.ensure_ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            jobs = s.execute(
                select(*_SHOWN)
                .where(Job.kind == KIND)
                .order_by(Job.created_utc.desc(), Job.id.desc())
            ).all()
            running = q.slot_holder(s, KIND)
        logs = paths.job_dir(self.settings, "")
        last, listed = self._listed, {}
        for row in jobs:
            kept = last.get(row.id)
            if kept is None or kept[0] != row or kept[1].log_tail != _tail(logs / row.id):
                kept = (row, self._to_model(row, logs))
            listed[row.id] = kept
        self._listed = listed
        return LabJobList(items=[model for _, model in listed.values()], running=running)

    def worker_online(self) -> bool:
        self.ensure_ready()
        return q.live_workers(self.db, self.settings.JOB_STALE_S) > 0

    # ------------------------------------------------------------- writes
    def _new_id(self, req: LabJobRequest) -> str:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{req.mode}-s{req.seed}"
        jid, n = base, 1
        with self.db.session() as s:
            while (
                s.get(Job, jid) is not None
                or paths.job_dir(self.settings, jid).exists()
                or paths.out_dir(self.settings, jid).exists()
            ):
                n += 1
                jid = f"{base}-{n}"
        return jid

    def submit(self, req: LabJobRequest) -> LabJob:
        """Queue a job, or raise 409 naming the one in progress. The slot is a unique column, so
        two requests (even to two API processes) can never both start."""
        self.ensure_ready()
        if req.mode == "real":
            require_live_model(self.settings)
        jid = self._new_id(req)
        try:
            q.enqueue(self.db, jid, KIND, req.model_dump())
        except q.SlotBusyError as busy:
            raise _busy(busy.job_id) from None
        return self.get(jid)

    async def cancel(self, job_id: str) -> LabJob:
        """Cancel a job. A running job's worker stops its process and removes the partial
        result; this waits for that (as before I-27) so the response is final."""
        return await asyncio.to_thread(self._cancel, job_id)

    def _cancel(self, job_id: str) -> LabJob:
        self.get(job_id)
        mark = q.last_event_id(self.db)
        before = q.request_cancel(self.db, job_id)
        if before == "running":
            deadline = time.monotonic() + CANCEL_WAIT_S
            while time.monotonic() < deadline:
                if q.has_finished_event(self.db, job_id, mark):
                    break
                time.sleep(0.05)
            else:  # no worker answered (it died): clean up here
                shutil.rmtree(paths.out_dir(self.settings, job_id), ignore_errors=True)
                q.cancelled_cleanup_done(self.db, job_id)
        elif before in ("queued", "interrupted"):
            shutil.rmtree(paths.out_dir(self.settings, job_id), ignore_errors=True)
        self._on_runs_changed()
        return self.get(job_id)

    def retry(self, job_id: str) -> LabJob:
        self.get(job_id)
        try:
            q.retry(self.db, job_id)
        except q.SlotBusyError as busy:
            raise _busy(busy.job_id) from None
        except ValueError as status:
            raise ProblemError(
                409, "not-retryable", f"only an interrupted job can be retried; it is {status}"
            ) from None
        return self.get(job_id)

    # ------------------------------------------------------------- events
    async def relay(self, poll_s: float | None = None) -> None:
        """Publish new ``job_events`` rows to the broadcaster, in order, forever."""
        interval = poll_s or self.settings.JOB_EVENTS_POLL_S
        while True:  # server mode with an old schema: wait for `db upgrade`, do not die (I-34)
            try:
                await asyncio.to_thread(self.ensure_ready)
                break
            except ProblemError:
                await asyncio.sleep(max(interval, 1.0))
        last = await asyncio.to_thread(q.last_event_id, self.db)
        while True:
            try:
                rows = await asyncio.to_thread(q.events_after, self.db, last)
            except Exception:
                log.exception("reading job events failed")
                rows = []
            if rows:
                self._on_runs_changed()
                for ev in rows:
                    if ev.type not in PUBLIC_TYPES:  # e.g. studio.job.finished: internal only
                        continue
                    self.events.publish(
                        ev.type,  # type: ignore[arg-type]
                        experiment=ev.experiment,
                        round_id=ev.round,
                        payload=ev.payload,
                    )
                last = rows[-1].id
                continue
            await asyncio.sleep(interval)
