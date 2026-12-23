"""Cached, read-only artifact readers.

Files are re-read when their (mtime, size) changes, so results of a run that is still going
appear without restarting the API. Nothing here writes, and nothing here opens ``_labels``.
"""

from __future__ import annotations

import json
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel

from delora_common.artifacts import load_artifact, read_metadata
from delora_common.hashing import sha256_file, tensors_content_hash
from delora_common.policy import FirewallPolicy, load_policy

T = TypeVar("T")
M = TypeVar("M", bound=BaseModel)
_ABSENT = (FileNotFoundError, NotADirectoryError, IsADirectoryError)
#: Runs write their files in place. One caught in the middle is read again after this.
SECOND_LOOK_S = 0.02


def second_look(read: Callable[[], T]) -> T:
    """``read()``, and once more a moment later if it met a file that is still being written."""
    try:
        return read()
    except ValueError:
        time.sleep(SECOND_LOOK_S)
        return read()


class _FileCache:
    """LRU of what was read from a file, per path and kind. Only the newest version of a file (by
    mtime and size) is kept: an audit log that grows for hours takes the room of one."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self._data: OrderedDict[tuple[str, str], tuple[tuple[int, int], Any]] = OrderedDict()
        self._lock = Lock()

    def get(self, path: Path, kind: str, load: Callable[[Path], T]) -> T:
        st = path.stat()
        key, version = (str(path), kind), (st.st_mtime_ns, st.st_size)
        with self._lock:
            kept = self._data.get(key)
            if kept is not None and kept[0] == version:
                self._data.move_to_end(key)
                return kept[1]  # type: ignore[no-any-return]
        value = load(path)
        with self._lock:
            self._data[key] = (version, value)
            self._data.move_to_end(key)
            while len(self._data) > self.capacity:
                self._data.popitem(last=False)
        return value


# The run list reads two files of every round. If they did not all fit, each list would read every
# file again; this has room for about 16,000 rounds, at a few kB each.
_cache = _FileCache(capacity=32_768)

# (run_tag, round_id) -> client_id -> audit line; the last line per client wins (re-runs append).
AuditTable = dict[tuple[str | None, str], dict[str, dict[str, Any]]]


def _load_json(path: Path) -> Any:
    return second_look(lambda: json.loads(path.read_text(encoding="utf-8")))


def _load_audit(path: Path) -> AuditTable:
    table: AuditTable = {}
    for rec in audit_lines(path):
        if rec:
            key = (rec.get("run_tag"), str(rec.get("round_id")))
            table.setdefault(key, {})[str(rec.get("client_id"))] = rec
    return table


def read_json(path: Path) -> Any | None:
    """Parsed JSON, or None if the file does not exist."""
    try:
        return _cache.get(path, "json", _load_json)
    except _ABSENT:
        return None


def read_model(path: Path, model: type[M]) -> M | None:
    """A validated artifact, or None if the file does not exist. It is shared between requests, so
    callers do not change it."""

    def load(p: Path) -> M | None:
        data = _load_json(p)
        return None if data is None else model.model_validate(data)

    try:
        return _cache.get(path, model.__name__, load)
    except _ABSENT:
        return None


def _load_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def read_yaml(path: Path) -> Any | None:
    """Parsed YAML, or None if the file does not exist."""
    try:
        return _cache.get(path, "yaml", _load_yaml)
    except _ABSENT:
        return None


def read_policy(path: Path) -> FirewallPolicy:
    """A validated policy file. Shared between requests, so callers do not change it."""
    return _cache.get(path, "policy", load_policy)


def file_sha256(path: Path) -> str:
    digest: str = _cache.get(path, "sha256", sha256_file)
    return digest


def _load_adapter(path: Path) -> tuple[str, bool]:
    tensors, meta = second_look(lambda: load_artifact(path))
    content = tensors_content_hash(tensors)
    return content, content == meta.content_sha256


def adapter_content(path: Path) -> tuple[str, bool] | None:
    """(sha256 of an adapter's numbers, equal to the one written into the file when it was saved);
    None for a file that is absent, not complete yet or not an adapter."""
    try:
        return _cache.get(path, "adapter", _load_adapter)
    except (*_ABSENT, ValueError):
        return None


def update_samples(path: Path) -> int | None:
    """How many training examples a node says it used, from the header of its update."""
    try:
        return _cache.get(path, "samples", lambda p: read_metadata(p).n_samples)
    except (*_ABSENT, ValueError):
        return None


def audit_table(path: Path) -> AuditTable:
    return _cache.get(path, "audit", _load_audit)


def _load_lines(path: Path) -> list[dict[str, Any]]:
    def read() -> list[dict[str, Any]]:
        with path.open(encoding="utf-8") as fh:
            return [json.loads(line) if line.strip() else {} for line in fh]

    return second_look(read)


def audit_lines(path: Path) -> list[dict[str, Any]]:
    """Every line of an audit log, index = 0-based line number (blank lines are ``{}``)."""
    return _cache.get(path, "lines", _load_lines)
