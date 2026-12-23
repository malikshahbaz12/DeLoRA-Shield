"""The worker loop: register, heartbeat, claim, run handlers in threads, stop cleanly."""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from delora_api.db import Database, migrate, utcnow
from delora_api.db import queue as q
from delora_api.db.models import WorkerRecord
from delora_api.settings import Settings
from delora_common.logging_utils import get_logger, log_context, set_level

log = get_logger("delora.worker")


@dataclass
class JobContext:
    """What a handler gets: the claimed job, the shared database and settings, and the events
    that tell it to stop (``stop``: worker shutting down, the job becomes interrupted)."""

    job: q.ClaimedJob
    db: Database
    settings: Settings
    stop: threading.Event
    poll_s: float = 0.2


Handler = Callable[[JobContext], None]


def default_handlers() -> dict[str, Handler]:
    from delora_worker.lab import run_lab_job
    from delora_worker.live import run_live_job
    from delora_worker.probe import run_probe_job
    from delora_worker.studio import run_studio_job

    return {
        "lab": run_lab_job,
        "studio": run_studio_job,
        "probe": run_probe_job,
        "live": run_live_job,
    }


@dataclass
class Worker:
    settings: Settings
    concurrency: int | None = None
    poll_s: float = 0.5
    handlers: dict[str, Handler] = field(default_factory=default_handlers)
    worker_id: str = field(
        default_factory=lambda: f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
    )

    def __post_init__(self) -> None:
        set_level(self.settings.LOG_LEVEL)
        self.db = Database(self.settings.DATABASE_URL)
        self.slots = self.concurrency or self.settings.WORKER_CONCURRENCY
        self.stop_event = threading.Event()
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        # Set by request_stop() (signal handlers); run() turns it into stop_event on its own thread.
        self._stop_requested = False

    # ------------------------------------------------------------- lifecycle
    def prepare(self) -> None:
        if self.settings.MODE == "local":
            migrate.upgrade(self.db.url)
        elif not migrate.is_current(self.db.url):
            raise SystemExit(
                "database schema is not current: run `python -m delora_api db upgrade` first"
            )
        with self.db.session() as s:
            s.add(
                WorkerRecord(
                    id=self.worker_id,
                    hostname=socket.gethostname(),
                    pid=os.getpid(),
                    concurrency=self.slots,
                    started_utc=utcnow(),
                    heartbeat_utc=utcnow(),
                )
            )

    def running(self) -> list[str]:
        with self._lock:
            return [jid for jid, t in self._threads.items() if t.is_alive()]

    def run(self) -> None:
        """Blocking loop until ``stop()``; then interrupts running jobs and deregisters."""
        self.prepare()
        log.info("worker started", extra={"worker": self.worker_id, "concurrency": self.slots})
        beat = threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True)
        beat.start()
        try:
            while not self.stop_event.is_set():
                if self._stop_requested:
                    self.stop_event.set()
                    break
                q.mark_stale(self.db, self.settings.JOB_STALE_S)
                claimed = None
                if len(self.running()) < self.slots:
                    claimed = q.claim_next(self.db, self.worker_id, list(self.handlers))
                if claimed is None:
                    self.stop_event.wait(self.poll_s)
                    continue
                self._start(claimed)
        finally:
            self._shutdown()
            beat.join(timeout=5)
            log.info("worker stopped", extra={"worker": self.worker_id})

    def stop(self) -> None:
        """Stop from another thread (tests, embedding). Not from a signal handler: see request_stop."""
        self.stop_event.set()

    def request_stop(self) -> None:
        """Async-signal-safe stop, for SIGTERM/SIGINT handlers: sets a plain flag and takes no lock.

        ``stop_event.set()`` takes the Event's internal lock; a handler calling it while the main
        thread is inside ``stop_event.wait()`` holding that lock deadlocks the worker. run() sees the
        flag within ``poll_s`` and sets the event itself.
        """
        self._stop_requested = True

    def start_in_thread(self) -> threading.Thread:
        t = threading.Thread(target=self.run, name=f"worker-{self.worker_id}", daemon=True)
        t.start()
        return t

    # ------------------------------------------------------------- internals
    def _start(self, job: q.ClaimedJob) -> None:
        ctx = JobContext(job=job, db=self.db, settings=self.settings, stop=self.stop_event)
        handler = self.handlers[job.kind]

        def target() -> None:
            # every log line of this job names it (threads do not inherit the context)
            with log_context(job_id=job.id, worker=self.worker_id):
                try:
                    handler(ctx)
                except Exception as exc:  # a handler bug must not kill the worker
                    log.exception("job crashed")
                    q.finish(self.db, job.id, "failed", error=f"worker error: {exc}")

        t = threading.Thread(target=target, name=f"job-{job.id}", daemon=True)
        with self._lock:
            self._threads[job.id] = t
        log.info("job claimed", extra={"job_id": job.id, "kind": job.kind, "attempt": job.attempt})
        t.start()

    def _heartbeat_loop(self) -> None:
        while not self.stop_event.wait(self.settings.JOB_HEARTBEAT_S):
            try:
                q.heartbeat(self.db, self.worker_id, self.running())
            except Exception:
                log.exception("heartbeat failed", extra={"worker": self.worker_id})

    def _shutdown(self) -> None:
        """Graceful stop (I-34): handlers see stop_event. A Detection Lab job stops its process
        and becomes interrupted; a Studio session finishes the round it is in, then pauses. Jobs
        still running after SHUTDOWN_GRACE_S are marked interrupted here, so they are resumable
        at once instead of after JOB_STALE_S (a Studio round cut short is run again on resume)."""
        with self._lock:
            jobs = dict(self._threads)
        deadline = time.monotonic() + self.settings.SHUTDOWN_GRACE_S
        for t in jobs.values():
            t.join(timeout=max(0.0, deadline - time.monotonic()))
        for jid, t in jobs.items():
            if t.is_alive():
                log.warning(
                    "job still running at shutdown; marking it interrupted", extra={"job_id": jid}
                )
                q.interrupt(
                    self.db,
                    jid,
                    "the worker stopped during a round; retry or resume it",
                )
        with self.db.session() as s:
            rec = s.get(WorkerRecord, self.worker_id)
            if rec is not None:
                rec.stopped_utc = utcnow()
        self.db.dispose()


logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
