"""Whether anybody still works on a round that has no verdicts (IF-API-22).

The folder of a round cannot say it: one that was stopped weeks ago looks like one whose nodes are
training. The database knows about Studio sessions, live runs and quick runs. A run from the command
line, or one of another installation on the same folder, is known by its files only: when nothing
was written for ``QUIET_S`` seconds, it counts as stopped.
"""

from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path

from sqlalchemy.orm import Session

from delora_api.db import queue as q
from delora_api.db.models import Job, LiveRun, StudioSession
from delora_api.index import RunEntry
from delora_api.lab.manager import LabManager
from delora_api.live.service import RUNNING as LIVE_RUNNING
from delora_api.ops.import_run import read_import
from delora_api.studio.service import ACTIVE as SESSION_ACTIVE

#: One node trains for minutes, also the largest model of the project on a small GPU.
QUIET_S = 3600.0


def at_work(lab: LabManager, entry: RunEntry, rdir: Path) -> bool:
    if entry.variant is not None and entry.experiment in ("studio", "live", "lab"):
        lab.ensure_ready()
        with lab.db.session() as s:
            known = _owner(s, entry.experiment, entry.variant)
        if known is not None:
            return known
    if read_import(entry.path, variant=entry.variant is not None) is not None:
        return False  # finished elsewhere before it was brought here
    return time.time() - _last_written(rdir) < QUIET_S


def _owner(s: Session, kind: str, run: str) -> bool | None:
    """What the maker of the run says of itself; None when this database does not know it."""
    if kind == "lab":
        job = s.get(Job, run)
        return None if job is None else job.status in q.ACTIVE
    if kind == "live":
        live = s.get(LiveRun, run)
        return None if live is None else live.status in LIVE_RUNNING
    session = s.get(StudioSession, run)
    if session is None:
        return None
    # After a power cut the session says "running" until somebody opens it; its job is found dead.
    job = None if session.job_id is None else s.get(Job, session.job_id)
    return session.status in SESSION_ACTIVE and (job is None or job.status in q.ACTIVE)


def _last_written(rdir: Path) -> float:
    newest = 0.0
    for folder in (rdir, rdir / "updates"):
        with contextlib.suppress(FileNotFoundError):
            newest = max(newest, folder.stat().st_mtime)
            with os.scandir(folder) as entries:
                for e in entries:
                    newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
    return newest
