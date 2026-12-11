"""Append-only verdict audit log (JSON Lines), IF-ENGINE-3.

One line per verdict: timestamp, client_id, round_id, verdict, stage, reasons, scores,
policy_version, policy_hash, evidence_hash, extra. Lines are only ever appended; the file is
opened in append mode and never rewritten. Later this log feeds the dashboard (M6) and is the
evidence trail for slash claims (M5).
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from delora_common.schemas import VerdictRecord


class AuditLog:
    """Append-only JSONL writer/reader."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, records: Iterable[VerdictRecord], *, run_tag: str | None = None) -> int:
        """Append ``records``; returns the number written. Flushes and fsyncs once."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        n = 0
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

    def read(self) -> Iterator[dict[str, Any]]:
        """Yield every record in file order (empty if the log does not exist)."""
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield json.loads(line)
