"""Cached, read-only artifact readers.

Files are re-read when their (mtime, size) changes, so results of a run that is still going
appear without restarting the API. Nothing here writes, and nothing here opens ``_labels``.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from typing import Any, TypeVar

from delora_common.hashing import sha256_file

T = TypeVar("T")


class _FileCache:
    """Small LRU keyed by (path, mtime_ns, size)."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self._data: OrderedDict[tuple[str, int, int, str], Any] = OrderedDict()
        self._lock = Lock()

    def get(self, path: Path, kind: str, load: Callable[[Path], T]) -> T:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, kind)
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]  # type: ignore[no-any-return]
        value = load(path)
        with self._lock:
            self._data[key] = value
            while len(self._data) > self.capacity:
                self._data.popitem(last=False)
        return value


_cache = _FileCache(capacity=4096)

# (run_tag, round_id) -> client_id -> audit line; the last line per client wins (re-runs append).
AuditTable = dict[tuple[str | None, str], dict[str, dict[str, Any]]]


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_audit(path: Path) -> AuditTable:
    table: AuditTable = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            key = (rec.get("run_tag"), str(rec.get("round_id")))
            table.setdefault(key, {})[str(rec.get("client_id"))] = rec
    return table


def read_json(path: Path) -> Any | None:
    """Parsed JSON, or None if the file does not exist."""
    if not path.is_file():
        return None
    return _cache.get(path, "json", _load_json)


def file_sha256(path: Path) -> str:
    digest: str = _cache.get(path, "sha256", sha256_file)
    return digest


def audit_table(path: Path) -> AuditTable:
    return _cache.get(path, "audit", _load_audit)


def _load_lines(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) if line.strip() else {} for line in fh]


def audit_lines(path: Path) -> list[dict[str, Any]]:
    """Every line of an audit log, index = 0-based line number (blank lines are ``{}``)."""
    return _cache.get(path, "lines", _load_lines)
