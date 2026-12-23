"""``python -m delora_worker`` (``make worker``): run the job worker until SIGTERM or Ctrl-C.

On SIGTERM or SIGINT the worker stops claiming, stops its running job processes and marks those
jobs ``interrupted`` (retry them from the console or ``POST /api/v1/lab/jobs/{id}/retry``).

``python -m delora_worker --check`` starts no worker: it exits 0 when a worker of this computer sent
a heartbeat within ``JOB_STALE_S``, else 1 (the health check of the worker's container, ADR-024).
"""

from __future__ import annotations

import argparse
import datetime as dt
import signal
import socket
import sys
from types import FrameType

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from delora_api.db import Database, utcnow
from delora_api.db.models import WorkerRecord
from delora_api.settings import Settings
from delora_worker.worker import Worker


def alive(settings: Settings, hostname: str) -> bool:
    """Whether a worker on ``hostname`` sent a heartbeat within ``JOB_STALE_S``."""
    cutoff = utcnow() - dt.timedelta(seconds=settings.JOB_STALE_S)
    with Database(settings.DATABASE_URL).session() as s:
        found = s.execute(
            select(WorkerRecord.id)
            .where(
                WorkerRecord.hostname == hostname,
                WorkerRecord.stopped_utc.is_(None),
                WorkerRecord.heartbeat_utc >= cutoff,
            )
            .limit(1)
        ).first()
    return found is not None


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="delora-worker", description=__doc__)
    ap.add_argument("--concurrency", type=int, default=None, help="jobs at the same time")
    ap.add_argument(
        "--check", action="store_true", help="exit 0 when this computer's worker is alive, else 1"
    )
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.check:
        try:
            ok = alive(Settings(), socket.gethostname())
        except SQLAlchemyError as exc:
            sys.stderr.write(f"delora-worker: the database does not answer: {exc}\n")
            ok = False
        raise SystemExit(0 if ok else 1)
    worker = Worker(Settings(), concurrency=args.concurrency)

    def _stop(_sig: int, _frame: FrameType | None) -> None:
        worker.request_stop()  # async-signal-safe: no locks, no logging

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    worker.run()


if __name__ == "__main__":
    main()
