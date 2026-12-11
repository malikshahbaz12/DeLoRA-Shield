"""Run index: the only way a request reaches a file (I-13, "indexed ids").

RUNS_DIR is scanned for round folders (``round-NNN``), either directly under an experiment
folder or under one sweep variant folder. Each such folder set gets an id:

* ``<experiment>`` when the rounds sit directly under it;
* ``<experiment>--<variant>`` otherwise, with every character outside ``[A-Za-z0-9_-]``
  replaced by ``_`` (``e2_detection--backdoor-r0_4-a0_5-s0``).

Requests name ids, never paths: an id is checked against ``ID_RE`` and then looked up in the
index; unknown ids are 404. Folders starting with ``_`` or ``.`` (``_labels``, ``_shared``,
``_logs``) and symbolic links are never indexed, and every indexed path is checked to sit
inside RUNS_DIR.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ROUND_RE = re.compile(r"^round-\d{3,6}$")
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")
log = logging.getLogger("delora.api")


@dataclass(frozen=True)
class RunEntry:
    id: str
    experiment: str
    variant: str | None
    path: Path
    rounds: tuple[str, ...]

    def round_dir(self, round_id: str) -> Path | None:
        return self.path / round_id if round_id in self.rounds else None


def _visible_dirs(folder: Path) -> list[Path]:
    out = []
    for p in sorted(folder.iterdir()):
        if p.name.startswith(("_", ".")) or p.is_symlink() or not p.is_dir():
            continue
        out.append(p)
    return out


def _rounds(folder: Path) -> tuple[str, ...]:
    return tuple(p.name for p in _visible_dirs(folder) if ROUND_RE.match(p.name))


def _inside(root: Path, p: Path) -> bool:
    return p.resolve().is_relative_to(root)


def scan(runs_root: Path) -> dict[str, RunEntry]:
    """Index every experiment/variant folder that holds rounds."""
    index: dict[str, RunEntry] = {}
    if not runs_root.is_dir():
        return index

    def add(entry: RunEntry) -> None:
        if not ID_RE.match(entry.id):
            log.warning("run id skipped (invalid)", extra={"run_id": entry.id[:80]})
        elif entry.id in index:
            log.warning("run id skipped (duplicate)", extra={"run_id": entry.id})
        elif _inside(runs_root, entry.path):
            index[entry.id] = entry

    for exp_dir in _visible_dirs(runs_root):
        direct = _rounds(exp_dir)
        if direct:
            add(RunEntry(exp_dir.name, exp_dir.name, None, exp_dir, direct))
        for var_dir in _visible_dirs(exp_dir):
            rounds = _rounds(var_dir)
            if rounds and not ROUND_RE.match(var_dir.name):
                rid = f"{exp_dir.name}--{_UNSAFE.sub('_', var_dir.name)}"
                add(RunEntry(rid, exp_dir.name, var_dir.name, var_dir, rounds))
    return index


class RunIndex:
    """Thread-safe, time-bounded cache of :func:`scan` (runs appear while experiments run)."""

    def __init__(self, runs_root: Path, ttl_s: float) -> None:
        self.root = runs_root
        self.ttl_s = ttl_s
        self._lock = threading.Lock()
        self._at = -float("inf")
        self._index: dict[str, RunEntry] = {}

    def entries(self) -> dict[str, RunEntry]:
        with self._lock:
            now = time.monotonic()
            if now - self._at > self.ttl_s:
                self._index = scan(self.root)
                self._at = now
            return self._index

    def invalidate(self) -> None:
        """Rescan on the next read: a writer in this process (the Detection Lab) changed runs/."""
        with self._lock:
            self._at = -float("inf")

    def get(self, run_id: str) -> RunEntry | None:
        if not ID_RE.match(run_id):
            return None
        return self.entries().get(run_id)

    def relative(self, p: Path) -> str:
        return p.resolve().relative_to(self.root).as_posix()
