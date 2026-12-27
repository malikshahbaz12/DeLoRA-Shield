"""Turns new run artifacts into events (1 s polling; no extra dependency).

Watched, for every indexed run except Detection Lab runs (the lab worker reports those itself):

* a new round folder                    -> ``round.started``
* new complete lines in an audit log    -> ``client.validated`` + ``verdict.issued`` per line
* a new or rewritten round_result.json  -> ``stage1.completed`` + ``round.completed``
* the round's merged adapter            -> ``round.aggregated`` (written after the round's result)
* a round more in federated_state.json  -> ``round.measured`` (the new model was measured)
* a new or rewritten results.json       -> ``results.updated`` (written after the last round)

Every pass rescans RUNS_DIR, so a new run is noticed within one interval; requests between two
passes reuse that scan. State present when the API starts is recorded silently: only changes
become events. A pass costs more with every round there is; when it has computed for more than a
quarter of the interval, the next one waits longer (``REST``).
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

from delora_api.events.broadcaster import Broadcaster, EventType
from delora_api.index import RunEntry, RunIndex
from delora_api.measured import STATE_FILE, federated_rounds, measured
from delora_api.readers import read_json

_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")
MERGED = "global_out.safetensors"
#: The rest after a pass, as a multiple of the time it has computed: all passes together never take
#: more than a fifth of the one core that also answers the requests (ADR-029).
REST = 4
Pending = list[tuple[EventType, str | None, str | None, dict[str, Any]]]


class Tailer:
    def __init__(self, index: RunIndex) -> None:
        self.index = index
        self.rounds: set[tuple[str, str]] = set()
        self.offsets: dict[Path, int] = {}
        self.versions: dict[Path, int] = {}
        self.measured: dict[str, set[str]] = {}  # run id -> rounds its state file holds
        self.primed = False

    def _changed(self, path: Path) -> bool:
        """True once per version of a file: new, or rewritten since the last pass."""
        try:
            version = path.stat().st_mtime_ns
        except OSError:
            return False
        if self.versions.get(path) == version:
            return False
        self.versions[path] = version
        return self.primed

    def _entries(self) -> list[RunEntry]:
        return [e for e in self.index.entries().values() if e.experiment != "lab"]

    def _audit_owner(self, path: Path, rec: dict[str, Any]) -> str | None:
        exp_dir = path.parent
        rel = exp_dir.relative_to(self.index.root).parts
        tag = rec.get("run_tag")
        if len(rel) == 1 and isinstance(tag, str) and "|" in tag:
            return f"{rel[0]}--{_UNSAFE.sub('_', tag.split('|', 1)[0])}"
        return "--".join(rel[:1] + tuple(_UNSAFE.sub("_", p) for p in rel[1:])) if rel else None

    def scan(self) -> Pending:
        """One polling pass; returns events to publish (none on the first pass)."""
        self.index.invalidate()
        out: Pending = []
        finished: Pending = []  # round results go last: verdicts precede round.completed
        audits: set[Path] = set()
        for e in self._entries():
            for p in (e.path / "audit.jsonl", e.path.parent / "audit.jsonl"):
                if p.is_file() and p.parent != self.index.root:
                    audits.add(p)
            for rid in e.rounds:
                if (e.id, rid) not in self.rounds:
                    self.rounds.add((e.id, rid))
                    if self.primed:
                        out.append(("round.started", e.id, rid, {}))
                rr = e.path / rid / "round_result.json"
                if self._changed(rr):
                    finished += self._result_events(e.id, rid, rr)
                if self._changed(e.path / rid / MERGED):
                    finished.append(("round.aggregated", e.id, rid, {"artifact": MERGED}))
            finished += self._measured_events(e)
        for path in sorted(audits):
            out += self._audit_events(path)
        for path in sorted(self.index.root.glob("[!_.]*/results.json")):
            if self._changed(path):
                name = path.relative_to(self.index.root).as_posix()
                finished.append(("results.updated", None, None, {"results_file": name}))
        self.primed = True
        return out + finished

    def _measured_events(self, e: RunEntry) -> Pending:
        path = e.path / STATE_FILE
        if not self._changed(path) and e.id in self.measured:
            return []
        rounds = federated_rounds(e.path)
        new = sorted(set(rounds) - self.measured.get(e.id, set()))
        self.measured[e.id] = set(rounds)
        if not self.primed:
            return []
        values = measured(e)
        return [
            ("round.measured", e.id, rid, dict(zip(("cta", "asr"), values[rid], strict=True)))
            for rid in new
            if rid in values
        ]

    def _result_events(self, exp: str, rid: str, path: Path) -> Pending:
        try:
            doc = read_json(path)
        except (OSError, ValueError):
            return []
        if not isinstance(doc, dict):
            return []
        thr = doc.get("threshold") or {}
        return [
            (
                "stage1.completed",
                exp,
                rid,
                {
                    "spectral_ratio": doc.get("spectral_ratio"),
                    "stage1_ms": doc.get("stage1_ms"),
                    "threshold": thr.get("value"),
                    "statistic": thr.get("statistic"),
                },
            ),
            (
                "round.completed",
                exp,
                rid,
                {"verdict_counts": doc.get("verdict_counts"), "run_tag": doc.get("run_tag")},
            ),
        ]

    def _audit_events(self, path: Path) -> Pending:
        size = path.stat().st_size
        start = self.offsets.get(path)
        if start is None or not self.primed:
            self.offsets[path] = size
            return []
        if size < start:  # truncated (should not happen to an append-only log): restart at end
            self.offsets[path] = size
            return []
        if size == start:
            return []
        with path.open("rb") as fh:
            fh.seek(start)
            chunk = fh.read(size - start)
        end = chunk.rfind(b"\n") + 1  # only complete lines
        self.offsets[path] = start + end
        out: Pending = []
        for raw in chunk[:end].splitlines():
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            exp, rid, cid = self._audit_owner(path, rec), rec.get("round_id"), rec.get("client_id")
            out.append(
                (
                    "client.validated",
                    exp,
                    rid,
                    {"client_id": cid, "passed": rec.get("stage") != "stage0"},
                )
            )
            out.append(
                (
                    "verdict.issued",
                    exp,
                    rid,
                    {
                        "client_id": cid,
                        "verdict": rec.get("verdict"),
                        "stage": rec.get("stage"),
                        "reasons": rec.get("reasons", []),
                        "run_tag": rec.get("run_tag"),
                    },
                )
            )
        return out


def _pass(tailer: Tailer) -> tuple[Pending, float]:
    """One pass and the seconds it has computed."""
    began = time.thread_time()
    try:
        pending = tailer.scan()
    except Exception:  # a half-written file must never stop the stream
        pending = []
    return pending, time.thread_time() - began


async def run(tailer: Tailer, events: Broadcaster, interval_s: float) -> None:
    while True:
        pending, computed_s = await asyncio.to_thread(_pass, tailer)
        if pending:
            # A file may have been written after this pass listed the folder: what a page asks for
            # because of an event has to be read after the event.
            tailer.index.invalidate()
        for type_, exp, rid, payload in pending:
            events.publish(type_, experiment=exp, round_id=rid, payload=payload)
        await asyncio.sleep(max(interval_s, REST * computed_s))
