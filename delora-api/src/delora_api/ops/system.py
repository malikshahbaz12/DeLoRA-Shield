"""The Admin "System" page's data (I-34): versions, uptime, readiness, queue, workers, disk use
of RUNS_DIR, recent errors of this API process and recently failed or interrupted jobs."""

from __future__ import annotations

import collections
import datetime as dt
import logging
import os
import platform
import shutil
import threading
import time
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from delora_api import __version__
from delora_api.db import Database, migrate, utcnow
from delora_api.db.coltypes import iso
from delora_api.db.models import Job, WorkerRecord
from delora_api.ops.health import Readiness, readiness
from delora_api.settings import Settings

#: how long a RUNS_DIR size is reused (walking a large runs/ tree takes a while)
DISK_TTL_S = 60.0
RECENT_ERRORS = 50


class Versions(BaseModel):
    api: str
    engine: str
    python: str
    database: str = Field(description="Database dialect: sqlite or postgresql.")
    schema_revision: str | None
    schema_head: str | None


class QueueRow(BaseModel):
    kind: str
    queued: int
    running: int


class WorkerRow(BaseModel):
    id: str
    hostname: str
    pid: int
    concurrency: int
    started_utc: str | None
    heartbeat_utc: str | None
    heartbeat_age_s: float
    online: bool


class DiskUsage(BaseModel):
    runs_bytes: int = Field(description="Total size of the files under RUNS_DIR.")
    runs_files: int
    filesystem_total_bytes: int
    filesystem_free_bytes: int
    measured_utc: str


class RecentError(BaseModel):
    ts: str
    logger: str
    message: str
    error_type: str | None
    request_id: str | None
    job_id: str | None


class FailedJob(BaseModel):
    id: str
    kind: str
    status: str
    error: str | None
    finished_utc: str | None


class SystemStatus(BaseModel):
    deployment_mode: str
    started_utc: str
    uptime_s: float
    versions: Versions
    readiness: Readiness
    queue: list[QueueRow]
    workers: list[WorkerRow] = Field(description="Workers that have not stopped.")
    worker_stale_s: float = Field(
        description="A worker whose heartbeat is older than this is not online, and its running"
        " job counts as interrupted (DELORA_API_JOB_STALE_S)."
    )
    disk: DiskUsage | None = Field(description="None when RUNS_DIR does not exist.")
    recent_errors: list[RecentError] = Field(
        description=f"The last {RECENT_ERRORS} ERROR log lines of this API process, newest first."
    )
    recent_failed_jobs: list[FailedJob]


class ErrorBuffer(logging.Handler):
    """Keeps the last ERROR records of the ``delora`` loggers of this process."""

    def __init__(self, size: int = RECENT_ERRORS) -> None:
        super().__init__(level=logging.ERROR)
        self.records: collections.deque[RecentError] = collections.deque(maxlen=size)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            exc = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else None
            self.records.appendleft(
                RecentError(
                    ts=dt.datetime.fromtimestamp(record.created, dt.UTC)
                    .isoformat(timespec="seconds")
                    .replace("+00:00", "Z"),
                    logger=record.name,
                    message=record.getMessage()[:500],
                    error_type=exc,
                    request_id=_field(record, "request_id"),
                    job_id=_field(record, "job_id") or _field(record, "job"),
                )
            )
        except Exception:  # a broken log record must never break the request that logged it
            self.handleError(record)


def _field(record: logging.LogRecord, name: str) -> str | None:
    from delora_common.logging_utils import _CONTEXT

    value = getattr(record, name, None) or (_CONTEXT.get() or {}).get(name)
    return str(value) if value is not None else None


_ERRORS = ErrorBuffer()
_errors_attached = threading.Lock()


def error_buffer() -> ErrorBuffer:
    """The process's error buffer, attached to the ``delora`` logger once."""
    with _errors_attached:
        root = logging.getLogger("delora")
        if _ERRORS not in root.handlers:
            root.addHandler(_ERRORS)
    return _ERRORS


class DiskMeter:
    """Size of RUNS_DIR, measured at most every ``DISK_TTL_S`` seconds."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._value: DiskUsage | None = None
        self._at = 0.0

    def get(self) -> DiskUsage | None:
        with self._lock:
            if self._value is not None and time.monotonic() - self._at < DISK_TTL_S:
                return self._value
            if not self.root.is_dir():
                return None
            total = files = 0
            for dirpath, _dirs, names in os.walk(self.root):  # symlinks are not followed
                for n in names:
                    try:
                        st = os.lstat(os.path.join(dirpath, n))
                    except OSError:
                        continue
                    total += st.st_size
                    files += 1
            fs = shutil.disk_usage(self.root)
            self._value = DiskUsage(
                runs_bytes=total,
                runs_files=files,
                filesystem_total_bytes=fs.total,
                filesystem_free_bytes=fs.free,
                measured_utc=iso(utcnow()) or "",
            )
            self._at = time.monotonic()
            return self._value


def _engine_version() -> str:
    try:
        from delora_engine import __version__ as v

        return str(v)
    except Exception:
        return "unknown"


def system_status(
    db: Database, settings: Settings, started: dt.datetime, disk: DiskMeter
) -> SystemStatus:
    now = utcnow()
    try:
        rev = migrate.current_revision(db.url)
    except Exception:
        rev = None
    with db.session() as s:
        counts = s.execute(
            select(Job.kind, Job.status, func.count())
            .where(Job.status.in_(("queued", "running")))
            .group_by(Job.kind, Job.status)
        ).all()
        workers = list(
            s.execute(
                select(WorkerRecord)
                .where(WorkerRecord.stopped_utc.is_(None))
                .order_by(WorkerRecord.started_utc)
            ).scalars()
        )
        failed = list(
            s.execute(
                select(Job)
                .where(Job.status.in_(("failed", "interrupted")))
                .order_by(Job.finished_utc.desc())
                .limit(10)
            ).scalars()
        )
        by = {(k, st): n for k, st, n in counts}
        queue = [
            QueueRow(kind=k, queued=by.get((k, "queued"), 0), running=by.get((k, "running"), 0))
            for k in sorted({k for k, _, _ in counts})
        ]
        worker_rows = []
        for w in workers:
            age = max(0.0, (now - w.heartbeat_utc).total_seconds())
            worker_rows.append(
                WorkerRow(
                    id=w.id,
                    hostname=w.hostname,
                    pid=w.pid,
                    concurrency=w.concurrency,
                    started_utc=iso(w.started_utc),
                    heartbeat_utc=iso(w.heartbeat_utc),
                    heartbeat_age_s=round(age, 1),
                    online=age <= settings.JOB_STALE_S,
                )
            )
        failed_rows = [
            FailedJob(
                id=j.id,
                kind=j.kind,
                status=j.status,
                error=j.error,
                finished_utc=iso(j.finished_utc),
            )
            for j in failed
        ]
    return SystemStatus(
        deployment_mode=settings.MODE,
        started_utc=iso(started) or "",
        uptime_s=round((now - started).total_seconds(), 1),
        versions=Versions(
            api=__version__,
            engine=_engine_version(),
            python=platform.python_version(),
            database=db.dialect,
            schema_revision=rev,
            schema_head=migrate.head_revision(),
        ),
        readiness=readiness(db, settings),
        queue=queue,
        workers=worker_rows,
        worker_stale_s=settings.JOB_STALE_S,
        disk=disk.get(),
        recent_errors=list(error_buffer().records),
        recent_failed_jobs=failed_rows,
    )
