"""Append-only verdict audit log (JSON Lines), IF-ENGINE-3.

One line per verdict: timestamp, client_id, round_id, verdict, stage, reasons, scores,
policy_version, policy_hash, evidence_hash, extra. Lines are only ever appended; the file is
opened in append mode and never rewritten. Later this log feeds the dashboard (M6) and is the
evidence trail for slash claims (M5).

A run that is cut off while it writes can leave half a line behind. It stays where it is, the next
record starts on a line of its own, and readers name it and go on. Half a line at the very end is an
error for a reader, because somebody may be writing it, unless the reader knows that nobody is.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from delora_common.logging_utils import get_logger
from delora_common.schemas import VerdictRecord

log = get_logger("engine.audit")


class AuditLog:
    """Append-only JSONL writer/reader."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, records: Iterable[VerdictRecord], *, run_tag: str | None = None) -> int:
        """Append ``records``; returns the number written. Flushes and fsyncs once."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        n = 0
        self.close_half_line()
        with self.path.open("a", encoding="utf-8") as fh:
            for rec in records:
                line: dict[str, Any] = {"timestamp": ts, **rec.model_dump(mode="json")}
                if run_tag is not None:
                    line["run_tag"] = run_tag
                fh.write(json.dumps(line, sort_keys=True) + "\n")
                n += 1
            fh.flush()
            os.fsync(fh.fileno())
        return n

    def close_half_line(self) -> None:
        """End a line that was cut off while it was written. For the one who writes this log."""
        if not self.path.exists() or self.path.stat().st_size == 0:
            return
        with self.path.open("rb") as fh:
            fh.seek(-1, os.SEEK_END)
            whole = fh.read(1) == b"\n"
        if not whole:
            with self.path.open("ab") as fh:
                fh.write(b"\n")

    def read(self, *, cut_off: bool = False) -> Iterator[dict[str, Any]]:
        """Yield every record in file order (empty if the log does not exist).

        ``cut_off``: nobody writes the log any more, so half a line at its end is left out as well.
        """
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            for number, line in enumerate(fh, start=1):
                if not line.strip():
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    if not cut_off and not line.endswith("\n"):
                        raise
                    log.warning(
                        "unreadable audit line", extra={"file": self.path.name, "line": number}
                    )
