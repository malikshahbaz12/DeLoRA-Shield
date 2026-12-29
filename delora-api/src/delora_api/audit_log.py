"""A run's audit log: its pages, and the same records as a file.

The firewall appends one line per verdict and never changes one. A round that is scored again, with
another policy or with the same one, therefore has several records for each client.
``round_result.json`` names the scoring it counts by its ``run_tag``. The last line of that scoring
is the client's current record, which is also what the client list shows; every other record belongs
to an earlier scoring. For a round without a result nothing says which scoring counts.
"""

from __future__ import annotations

import datetime as dt
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from delora_api import service
from delora_api.csv_text import Cell, to_csv
from delora_api.index import RunEntry, RunIndex
from delora_api.problems import ProblemError
from delora_api.readers import audit_lines, unreadable_audit_lines
from delora_api.schemas import AuditPage, AuditRecord

MAX_LIMIT: Final = 200


@dataclass(frozen=True)
class AuditFilter:
    verdict: str | None = None
    client_id: str | None = None
    round_id: str | None = None
    #: A reason code such as "S1:SKEW_PROJECTED_PEER".
    reason: str | None = None
    #: A policy version.
    policy: str | None = None
    #: Leave out the records of earlier scorings.
    current_only: bool = False


@dataclass(frozen=True)
class _Log:
    """The records of one run in its log file, which other runs of a sweep may share."""

    path: Path
    #: Every line of the file; the place in this list is the line number.
    lines: list[dict[str, Any]]
    #: The lines of this run, in file order.
    own: list[int]
    #: Rounds that have a result, and the lines those results count.
    judged: frozenset[str]
    counted: frozenset[int]
    #: Policy versions, in the order in which they were first used.
    policies: list[str]

    def current(self, line: int) -> bool | None:
        return line in self.counted if self.lines[line]["round_id"] in self.judged else None

    def select(self, f: AuditFilter) -> list[int]:
        return [i for i in self.own if self._keep(i, f)]

    def _keep(self, line: int, f: AuditFilter) -> bool:
        rec = self.lines[line]
        return (
            (f.verdict is None or rec.get("verdict") == f.verdict)
            and (f.client_id is None or rec.get("client_id") == f.client_id)
            and (f.round_id is None or rec.get("round_id") == f.round_id)
            and (f.policy is None or rec.get("policy_version") == f.policy)
            and (f.reason is None or f.reason in {reason_code(r) for r in rec.get("reasons", [])})
            and (not f.current_only or line in self.counted)
        )

    def record(self, line: int) -> AuditRecord:
        rec = self.lines[line]
        return AuditRecord(
            line=line,
            timestamp=rec.get("timestamp"),
            run_tag=rec.get("run_tag"),
            round_id=rec["round_id"],
            client_id=rec["client_id"],
            verdict=rec["verdict"],
            stage=rec["stage"],
            scores={k: float(v) for k, v in (rec.get("scores") or {}).items()},
            reasons=[str(r) for r in rec.get("reasons", [])],
            policy_version=rec["policy_version"],
            policy_hash=rec["policy_hash"],
            evidence_hash=rec["evidence_hash"],
            extra=dict(rec.get("extra") or {}),
            current=self.current(line),
        )


def reason_code(reason: str) -> str:
    """``S1:SKEW_PROJECTED_PEER peer=0.40>0.28`` -> ``S1:SKEW_PROJECTED_PEER``."""
    return reason.split(" ", 1)[0]


def _file(index: RunIndex, entry: RunEntry) -> tuple[Path, bool] | None:
    """(audit log, owned): ``owned`` when the log belongs to this entry alone."""
    own = entry.path / "audit.jsonl"
    if own.is_file():
        return own, True
    shared = entry.path.parent / "audit.jsonl"
    if entry.variant and shared.is_file() and shared.resolve().parent != index.root:
        return shared, False
    return None


def _belongs(rec: dict[str, Any], entry: RunEntry, owned: bool) -> bool:
    if not rec or rec.get("round_id") not in entry.rounds:
        return False
    if owned:
        return True
    tag = rec.get("run_tag")
    return isinstance(tag, str) and tag.split("|", 1)[0] == entry.variant


def _open(index: RunIndex, entry: RunEntry) -> _Log:
    """Read once for everybody who asks until the next scan of the runs; a new verdict starts one
    (``RunIndex.invalidate``), so what a page asks for because of it holds the new record."""
    return index.shared(
        f"audit log of {entry.id}", lambda runs: _read(index, runs.get(entry.id, entry))
    )


def _read(index: RunIndex, entry: RunEntry) -> _Log:
    found = _file(index, entry)
    if found is None:
        raise ProblemError(404, "audit-missing", f"'{entry.id}' has no audit log")
    path, owned = found
    lines = audit_lines(path)
    own = [i for i, rec in enumerate(lines) if _belongs(rec, entry, owned)]
    cited = {
        rid: result.run_tag
        for rid in entry.rounds
        if (result := service._round_result(entry.path / rid)) is not None
    }
    last: dict[tuple[str, str], int] = {}
    for i in own:
        rid = lines[i]["round_id"]
        if rid in cited and lines[i].get("run_tag") == cited[rid]:
            last[rid, str(lines[i].get("client_id"))] = i
    used = list(dict.fromkeys(str(lines[i].get("policy_version")) for i in own))
    return _Log(path, lines, own, frozenset(cited), frozenset(last.values()), used)


def page(
    index: RunIndex,
    run_id: str,
    f: AuditFilter,
    *,
    cursor: int,
    limit: int,
    newest_first: bool = False,
) -> AuditPage:
    """Records in file order from line ``cursor``; the log is append-only, so a cursor never
    skips or repeats a record, even while new lines are appended.

    ``newest_first`` walks the other way: the records before line ``cursor``, or from the end of
    the log when it is 0. A page that starts at the end is a live tail: ask again and new records
    stand on top, while an older page keeps its place."""
    entry = service._entry(index, run_id)
    log = _open(index, entry)
    found = log.select(f)
    if newest_first:
        rest = found[: bisect_left(found, cursor or len(log.lines))][::-1]
    else:
        rest = found[bisect_left(found, cursor) :]
    shown = rest[:limit]
    following = None
    if len(rest) > limit:
        # the line the next, older page stands before, or the first record of the next page
        following = shown[-1] if newest_first else rest[limit]
    return AuditPage(
        experiment_id=entry.id,
        audit_log=index.relative(log.path),
        cursor=cursor,
        limit=limit,
        next_cursor=following,
        total=len(found),
        earlier=sum(log.current(i) is False for i in found),
        policies=log.policies,
        unreadable=unreadable_audit_lines(log.path),
        items=[log.record(i) for i in shown],
    )


# ---------------------------------------------------------------- the log as a file


def _key_score(r: AuditRecord) -> float | None:
    """The score the verdict rests on: the projected peer score, or the combined score before it."""
    return r.scores.get("projected_peer", r.scores.get("combined"))


#: Column name -> (heading in the console's table, value). The console asks for the columns it
#: shows, in its order; a test there compares the file with the table.
COLUMNS: Final[dict[str, tuple[str, Callable[[AuditRecord], Cell]]]] = {
    "line": ("Line", lambda r: r.line + 1),  # from 1, as the console and every editor count
    "timestamp": ("Time", lambda r: r.timestamp),
    "round_id": ("Round", lambda r: r.round_id),
    "client_id": ("Client", lambda r: r.client_id),
    "verdict": ("Verdict", lambda r: r.verdict.value),
    "reasons": ("Reason", lambda r: "; ".join(r.reasons)),
    "score": ("Key score", _key_score),
    "policy_version": ("Policy", lambda r: r.policy_version),
    "scoring": (
        "Scoring",
        lambda r: None if r.current is None else "current" if r.current else "earlier",
    ),
    "evidence_hash": ("Evidence", lambda r: r.evidence_hash),
    "run_tag": ("Run", lambda r: r.run_tag),
}


def columns(asked: str | None) -> list[str]:
    """``"line,verdict"`` -> the column names; every column when nothing is asked for."""
    if asked is None:
        return list(COLUMNS)
    names = asked.split(",")
    unknown = [n for n in names if n not in COLUMNS]
    if unknown:
        raise ProblemError(
            422, "unknown-column", f"no column {unknown[0][:40]!r}; known: {', '.join(COLUMNS)}"
        )
    return names


def export(
    index: RunIndex,
    run_id: str,
    f: AuditFilter,
    *,
    fmt: Literal["csv", "jsonl"],
    names: Sequence[str],
    newest_first: bool = False,
) -> tuple[str, str]:
    """(file name, text) of every record that matches. CSV holds the columns ``names``; JSONL holds
    each record as the firewall wrote it, byte for byte."""
    entry = service._entry(index, run_id)
    log = _open(index, entry)
    found = log.select(f)[:: -1 if newest_first else 1]
    if fmt == "jsonl":
        # Only ever longer than what was parsed: lines keep their place. A line that cannot be read
        # may hold anything; it belongs to no record.
        with log.path.open(encoding="utf-8", errors="replace") as fh:
            written = fh.readlines()
        text = "".join(written[i].rstrip("\n") + "\n" for i in found)
    else:
        picked = [COLUMNS[n] for n in names]
        rows = ([value(r) for _, value in picked] for r in map(log.record, found))
        text = to_csv([label for label, _ in picked], rows)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"audit-{entry.id}-{stamp}.{fmt}", text
