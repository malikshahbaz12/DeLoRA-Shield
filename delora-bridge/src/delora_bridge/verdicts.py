"""What a finished round says, read from its files (RUNS_DIR) and never changed.

A round is finished when its ``round_result.json`` is there: the firewall writes it last, after the
round's lines in the audit log. The bridge uses a round only when the two agree, by the same check
as the console (``delora_api.service``).

The verdict table is the evidence behind a report (ADR-020 A3). It is built from the audit log and
the round's result alone, so anybody who has them can build it again; its keccak256 is the
``metricsHash`` on the chain. ``delora-bridge verify`` does that comparison.
"""

from __future__ import annotations

import datetime as dt
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eth_utils.crypto import keccak

import delora_engine
from delora_api import service
from delora_api.index import RunIndex
from delora_api.problems import ProblemError
from delora_api.readers import UnreadableError, file_sha256, read_json
from delora_api.settings import Settings
from delora_common.hashing import canonical_json
from delora_common.node_wallet import round_name_on_chain
from delora_common.schemas import RoundResult
from delora_engine.firewall.round_result import FILE_NAME

SCHEMA = "delora-verdict-table/1"
MERGED = "global_out.safetensors"
#: A run writes its merged model after the verdicts. Without one after this time, none will come.
MERGE_GRACE_S = 30.0


class NotReadableError(RuntimeError):
    """The round's files do not fit together; the message says how."""


@dataclass(frozen=True)
class ClientFacts:
    client_id: str
    verdict: str
    #: the hash the client declared for its update: what it commits to
    declared_sha256: str | None
    #: the hash of the file the firewall read
    read_sha256: str | None
    file: Path

    @property
    def takes_part(self) -> bool:
        return self.declared_sha256 is not None

    @property
    def revealable(self) -> bool:
        """Only the file that the firewall judged may be revealed. The contract cannot check
        that, so the bridge does."""
        return self.declared_sha256 is not None and self.declared_sha256 == self.read_sha256


@dataclass(frozen=True)
class RoundFacts:
    run_id: str
    round_id: str
    folder: Path
    policy_hash: str
    clients: tuple[ClientFacts, ...]
    table: str

    @property
    def table_hash(self) -> str:
        return table_hash(self.table)

    @property
    def model_version(self) -> str:
        """The name of the round on the chain. It is unique, so an opened round is found again
        there even when the database is lost."""
        return round_name_on_chain(self.run_id, self.round_id, self.policy_hash)

    @property
    def blocked(self) -> list[str]:
        """The clients to report: Blocked, and nothing else (scope lock: Quarantine is no slash)."""
        return [c.client_id for c in self.clients if c.verdict == "BLOCK"]


def table_hash(table: str) -> str:
    return "0x" + bytes(keccak(text=table)).hex()


def build_table(
    run_id: str,
    result: RoundResult,
    lines: dict[str, dict[str, Any]],
    firewall_version: str = delora_engine.__version__,
) -> str:
    """The canonical JSON of the verdict table: sorted keys, no spaces, UTF-8.

    ``firewall_version`` is the one installed when the round was settled. A round's files do not
    say it, so it is the one thing that must be known to build an old table again."""
    clients = []
    for client_id in sorted(lines):
        rec = lines[client_id]
        extra = rec.get("extra") or {}
        clients.append(
            {
                "client_id": client_id,
                "verdict": rec["verdict"],
                "stage": rec["stage"],
                "reasons": rec.get("reasons", []),
                "scores": rec.get("scores") or {},
                "file_sha256": extra.get("file_sha256"),
                "evidence_hash": rec["evidence_hash"],
                "attribution": extra.get("attribution"),
                "stage2": extra.get("stage2"),
            }
        )
    return canonical_json(
        {
            "schema": SCHEMA,
            "run_id": run_id,
            "round_id": result.round_id,
            "run_tag": result.run_tag,
            "decided_utc": result.created_utc,
            "decision_rule": result.decision_rule,
            "firewall_version": firewall_version,
            "policy_version": result.policy_version,
            "policy_hash": result.policy_hash,
            "clients": clients,
        }
    )


class Rounds:
    """The runs of RUNS_DIR."""

    def __init__(self, settings: Settings) -> None:
        self.index = RunIndex(settings.runs_root(), ttl_s=0.5)

    def finished(self, run_id: str) -> list[str]:
        """The rounds of a run that have verdicts, in order. A round after one without verdicts
        waits: rounds are settled in the order in which they were made."""
        entry = self.index.get(run_id)
        if entry is None:
            return []
        out = []
        for round_id in entry.rounds:
            if not (entry.path / round_id / FILE_NAME).is_file():
                break
            out.append(round_id)
        return out

    def runs(self) -> list[str]:
        """The ids of all runs."""
        return sorted(self.index.entries())

    def exists(self, run_id: str) -> bool:
        return self.index.get(run_id) is not None

    def clients(self, run_id: str) -> list[str]:
        """The clients of a run's first round, finished or not."""
        entry = self.index.get(run_id)
        if entry is None:
            return []
        first = entry.path / entry.rounds[0]
        named = _object(first / "manifest.json").get("client_ids")
        if isinstance(named, list) and named:
            return sorted(str(n) for n in named)
        return sorted(p.stem for p in (first / "updates").glob("*.safetensors"))

    def is_live(self, run_id: str) -> bool:
        """A run whose updates are sent by nodes (ADR-023)."""
        entry = self.index.get(run_id)
        if entry is None:
            return False
        manifest = _object(entry.path / entry.rounds[0] / "manifest.json")
        return manifest.get("live") is True

    def finished_at(self, run_id: str, round_id: str) -> float:
        """When the verdicts of a round were made (seconds since 1970). The file is younger than
        they are when the run was imported or copied."""
        entry = self.index.get(run_id)
        assert entry is not None
        file = entry.path / round_id / FILE_NAME
        written = file.stat().st_mtime
        try:
            made = dt.datetime.fromisoformat(str(_object(file).get("created_utc"))).timestamp()
        except ValueError:
            return written
        return min(written, made + 1.0)  # the record leaves out the fraction of the second

    def facts(
        self, run_id: str, round_id: str, firewall_version: str = delora_engine.__version__
    ) -> RoundFacts:
        """Everything the chain needs to know about a round."""
        try:
            result, lines, _log = service.verdict_records(self.index, run_id, round_id)
        except ProblemError as exc:
            raise NotReadableError(exc.detail) from None
        entry = self.index.get(run_id)
        assert entry is not None
        folder = entry.path / round_id
        declared = _object(folder / "manifest.json").get("declared_sha256") or {}
        clients = []
        for client_id in sorted(lines):
            read = (lines[client_id].get("extra") or {}).get("file_sha256")
            clients.append(
                ClientFacts(
                    client_id=client_id,
                    verdict=str(lines[client_id]["verdict"]),
                    declared_sha256=_sha(declared.get(client_id)) or _sha(read),
                    read_sha256=_sha(read),
                    file=folder / "updates" / f"{client_id}.safetensors",
                )
            )
        return RoundFacts(
            run_id=run_id,
            round_id=round_id,
            folder=folder,
            policy_hash=result.policy_hash,
            clients=tuple(clients),
            table=build_table(run_id, result, lines, firewall_version),
        )


def merged_model(folder: Path) -> tuple[bool, Path | None]:
    """(whether it is known, the file) of the model a round made. Not every run makes one."""
    file = folder / MERGED
    if file.is_file():
        return True, file
    if (folder / service.MERGE_RECORD).is_file():
        return True, None
    age = time.time() - (folder / FILE_NAME).stat().st_mtime
    return age > MERGE_GRACE_S, None


def file_hash(file: Path) -> str:
    return file_sha256(file)


def _object(path: Path) -> dict[str, Any]:
    try:
        found = read_json(path)
    except UnreadableError as exc:
        raise NotReadableError(str(exc)) from None
    return found if isinstance(found, dict) else {}


def _sha(value: Any) -> str | None:
    """A sha256 in hex, or None for anything else."""
    if not isinstance(value, str) or len(value) != 64:
        return None
    try:
        int(value, 16)
    except ValueError:
        return None
    return value.lower()


def pretty(table: str) -> str:
    return json.dumps(json.loads(table), indent=1, ensure_ascii=False)
