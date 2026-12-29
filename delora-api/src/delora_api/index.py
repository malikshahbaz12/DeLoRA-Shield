"""Run index: the only way a request reaches a file (I-13, "indexed ids").

RUNS_DIR is scanned for round folders (``round-NNN``), either directly under an experiment
folder or under one sweep variant folder. Each such folder set gets an id:

* ``<experiment>`` when the rounds sit directly under it;
* ``<experiment>--<variant>`` otherwise (``e2_detection--backdoor-r0_4-a0_5-s0``).

In both, every character of the folder names outside ``[A-Za-z0-9_-]`` becomes ``_``.

Requests name ids, never paths: an id is checked against ``ID_RE`` and then looked up in the
index; unknown ids are 404. Folders starting with ``_`` or ``.`` (``_labels``, ``_shared``,
``_logs``) and symbolic links are never indexed: from the resolved RUNS_DIR down, only real
folders are entered, so every indexed path sits inside it.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ROUND_RE = re.compile(r"^round-\d{3,6}$")
# A run folder that may be added from outside: visible, no "..", at most as long as an id.
RUN_NAME_RE = re.compile(r"(?!.*\.\.)[A-Za-z0-9-][A-Za-z0-9._-]{0,63}")
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")
log = logging.getLogger("delora.api")
#: Seconds between two looks at runs/ for an id that the present list does not have
LOOK_AGAIN_S = 0.25
T = TypeVar("T")


@dataclass(frozen=True)
class RunEntry:
    id: str
    experiment: str
    variant: str | None
    path: Path
    rounds: tuple[str, ...]

    def round_dir(self, round_id: str) -> Path | None:
        return self.path / round_id if round_id in self.rounds else None


def run_id(name: str) -> str:
    """The id of a folder name: every character that an id may not have becomes ``_``."""
    return _UNSAFE.sub("_", name)


def real_folders(folder: Path) -> list[str]:
    """Names of the real folders in ``folder``, sorted; hidden ones and links are left out. The
    listing itself says what each entry is, so a scan costs one system call per folder."""
    try:
        with os.scandir(folder) as entries:
            return sorted(
                e.name
                for e in entries
                if not e.name.startswith(("_", ".")) and e.is_dir(follow_symlinks=False)
            )
    except (FileNotFoundError, NotADirectoryError):
        return []  # deleted since its parent was listed (a cancelled run)


def _rounds(names: list[str]) -> tuple[str, ...]:
    return tuple(n for n in names if ROUND_RE.match(n))


def scan(runs_root: Path) -> dict[str, RunEntry]:
    """Index every experiment/variant folder that holds rounds."""
    index: dict[str, RunEntry] = {}
    if not runs_root.is_dir() or runs_root.resolve() != runs_root:
        return index

    def add(entry: RunEntry) -> None:
        if not ID_RE.match(entry.id):
            log.warning("run id skipped (invalid)", extra={"run_id": entry.id[:80]})
        elif entry.id in index:
            log.warning("run id skipped (duplicate)", extra={"run_id": entry.id})
        else:
            index[entry.id] = entry

    for exp in real_folders(runs_root):
        exp_dir = runs_root / exp
        inner = real_folders(exp_dir)
        direct = _rounds(inner)
        if direct:
            add(RunEntry(run_id(exp), exp, None, exp_dir, direct))
        for var in inner:
            if ROUND_RE.match(var):
                continue
            rounds = _rounds(real_folders(exp_dir / var))
            if rounds:
                rid = f"{run_id(exp)}--{run_id(var)}"
                add(RunEntry(rid, exp, var, exp_dir / var, rounds))
    return index


class RunIndex:
    """Thread-safe, time-bounded cache of :func:`scan` (runs appear while experiments run)."""

    def __init__(self, runs_root: Path, ttl_s: float) -> None:
        self.root = runs_root
        self.ttl_s = ttl_s
        self._lock = threading.Lock()
        self._at = -float("inf")
        self._looked = -float("inf")
        self._index: dict[str, RunEntry] = {}
        self._building = threading.RLock()  # a shared value may be built from another one
        self._built_from: dict[str, RunEntry] | None = None
        self._built: dict[str, Any] = {}

    def entries(self) -> dict[str, RunEntry]:
        with self._lock:
            now = time.monotonic()
            if now - self._at > self.ttl_s:
                self._index = scan(self.root)
                self._at = now
            return self._index

    def _look_again(self) -> dict[str, RunEntry]:
        """For an id that the present scan does not have: it may be younger than the scan. When there
        is nothing new the old scan stays, and with it everything that was built from it."""
        with self._lock:
            now = time.monotonic()
            if now - max(self._at, self._looked) >= LOOK_AGAIN_S:
                self._looked = now
                fresh = scan(self.root)
                if fresh != self._index:
                    self._index, self._at = fresh, now
            return self._index

    def token(self) -> object | None:
        """Stands for the present scan: the same object while it is in use. None when the next
        read makes a new one."""
        with self._lock:
            return self._index if time.monotonic() - self._at <= self.ttl_s else None

    def invalidate(self) -> None:
        """Rescan on the next read, because runs/ has changed. Called before an event is sent, so
        that what a page asks for because of it is read after the change."""
        with self._lock:
            self._at = -float("inf")

    def shared(self, name: str, build: Callable[[dict[str, RunEntry]], T]) -> T:
        """A value built from the present scan, once for every request until the next scan. When an
        event arrives, all open pages ask for the same thing at the same moment; the first one
        builds it and the others wait for that. Callers do not change what they get."""
        with self._building:
            entries = self.entries()
            if self._built_from is not entries:
                self._built_from, self._built = entries, {}
            built = self._built  # of this scan, even if a new one starts while building
            if name not in built:
                built[name] = build(entries)
            value: T = built[name]
            return value

    def get(self, run_id: str, round_id: str | None = None) -> RunEntry | None:
        """The run with this id. ``round_id`` names the round that is wanted from it: like the run,
        it may have been written a moment ago."""
        if not ID_RE.match(run_id):
            return None
        entry = self.entries().get(run_id)
        young = round_id is not None and ROUND_RE.match(round_id)
        if entry is None or (young and round_id not in entry.rounds):
            entry = self._look_again().get(run_id)
        return entry

    def relative(self, p: Path) -> str:
        return p.resolve().relative_to(self.root).as_posix()
