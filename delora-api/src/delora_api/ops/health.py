"""Liveness and readiness (I-34).

``/healthz`` answers while the process serves requests. ``/readyz`` answers 200 only when the
API can do its work: the database is reachable at the code's migration head, a worker has sent
a heartbeat within ``JOB_STALE_S`` (when the lab and Studio are enabled; otherwise no worker is
needed), and RUNS_DIR is a writable directory. Details are short and never contain paths,
addresses or credentials: the endpoints are public.
"""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import text

from delora_api.db import Database, migrate
from delora_api.db import queue as q
from delora_api.settings import Settings
from delora_common.logging_utils import get_logger

log = get_logger("api.health")

CheckStatus = Literal["ok", "fail", "not_required"]


class Liveness(BaseModel):
    status: Literal["ok"]


class Check(BaseModel):
    status: CheckStatus
    detail: str | None = None


class Readiness(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, Check] = Field(
        description="database, worker, runs_dir: ok, fail or not_required, with a short reason."
    )


def check_database(db: Database) -> Check:
    try:
        with db.session() as s:
            rev = s.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        log.warning("readiness: database unreachable", exc_info=True)
        return Check(status="fail", detail="database unreachable")
    head = migrate.head_revision()
    if rev != head:
        return Check(status="fail", detail=f"schema at {rev}, code needs {head}")
    return Check(status="ok", detail=f"schema {rev}")


def check_worker(db: Database, settings: Settings) -> Check:
    if not settings.LAB_ENABLED:
        return Check(status="not_required", detail="the lab and Studio are disabled")
    try:
        live = q.live_workers(db, settings.JOB_STALE_S)
    except Exception:
        return Check(status="fail", detail="database unreachable")
    if live == 0:
        return Check(
            status="fail", detail=f"no worker heartbeat in the last {settings.JOB_STALE_S:.0f} s"
        )
    return Check(status="ok", detail=f"{live} worker{'s' if live != 1 else ''} online")


def check_runs_dir(settings: Settings) -> Check:
    root = settings.runs_root()
    if not root.is_dir():
        return Check(status="fail", detail="RUNS_DIR does not exist")
    if not os.access(root, os.W_OK | os.X_OK):
        return Check(status="fail", detail="RUNS_DIR is not writable")
    return Check(status="ok")


def readiness(db: Database, settings: Settings) -> Readiness:
    checks = {
        "database": check_database(db),
        "worker": check_worker(db, settings),
        "runs_dir": check_runs_dir(settings),
    }
    ok = all(c.status != "fail" for c in checks.values())
    return Readiness(status="ready" if ok else "not_ready", checks=checks)
