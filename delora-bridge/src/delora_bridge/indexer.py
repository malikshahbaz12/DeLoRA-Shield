"""What the chain said: the contracts' events, copied to the database once they are confirmed.

The console shows a round's phase, its deadlines and its slashing from these rows only, never from
what the bridge meant to do. An event counts after ``CONFIRMATIONS`` blocks. Should the chain take
a block back all the same, the events of that block and later ones are removed and read again, and a
round that was settled, but whose end is not there any more, is open again.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from delora_api.db import utcnow
from delora_api.db.models import ChainDeployment, ChainEvent, ChainRound
from delora_bridge.chain_client import ChainClient, Log
from delora_bridge.records import (
    NOT_JUDGED,
    SLASH_EXECUTED,
    Records,
    announce,
    announce_round,
)
from delora_common.logging_utils import get_logger

log = get_logger("bridge.indexer")

#: Blocks asked for in one request; providers refuse long ranges.
CHUNK = 2000


class Indexer:
    def __init__(self, client: ChainClient, records: Records, confirmations: int) -> None:
        self.client = client
        self.records = records
        self.confirmations = confirmations
        self._looked = False

    def poll(self) -> bool:
        """Read the blocks that were confirmed since the last time. True when something changed."""
        last = self.client.head() - self.confirmations + 1
        changed = lost = self._undo_removed_blocks()
        first = self._cursor() + 1
        while first <= last:
            end = min(first + CHUNK - 1, last)
            changed |= self._store(self.client.events(first, end), end)
            first = end + 1
        if lost or not self._looked:
            changed |= self._open_again()
            self._looked = True
        return changed

    def _cursor(self) -> int:
        with self.records.db.session() as s:
            row = s.get(ChainDeployment, self.records.id)
            assert row is not None
            return row.first_block - 1 if row.indexed_block is None else row.indexed_block

    # ------------------------------------------------------------- writing
    def _store(self, events: list[Log], end: int) -> bool:
        """Write events and the cursor together, so that none is missed or counted twice."""
        with self.records.db.session() as s:
            deployment = s.get(ChainDeployment, self.records.id)
            assert deployment is not None
            rounds: set[int] = set()
            for e in events:
                number = int(e.args["roundId"]) if "roundId" in e.args else None
                s.add(
                    ChainEvent(
                        deployment_id=self.records.id,
                        chain_id=deployment.chain_id,
                        block_number=e.block_number,
                        block_hash=e.block_hash,
                        block_time_utc=_utc(e.block_time),
                        tx_hash=e.tx_hash,
                        log_index=e.log_index,
                        contract=e.contract,
                        name=e.name,
                        args=e.args,
                        chain_round_id=number,
                    )
                )
                if number is not None:
                    rounds.add(number)
            deployment.indexed_block = end
            s.flush()
            self._apply(s, rounds)
            for e in events:
                if e.name == "SlashingFinalized":
                    self._announce_slash(s, e)
        return bool(events)

    def _announce_slash(self, s: Session, e: Log) -> None:
        number = int(e.args["roundId"])
        row = self._row(s, number)
        attackers = s.scalar(
            select(func.count())
            .select_from(ChainEvent)
            .where(
                ChainEvent.deployment_id == self.records.id,
                ChainEvent.chain_round_id == number,
                ChainEvent.name == "StakeSlashed",
            )
        )
        announce(
            s,
            SLASH_EXECUTED,
            row.run_id if row else None,
            row.round_id if row else None,
            {
                "run_id": row.run_id if row else None,
                "round_id": row.round_id if row else None,
                "attackers": int(attackers or 0),
                "burned": e.args["burned"],
                "redistributed": e.args["redistributed"],
            },
        )

    # ------------------------------------------------------------- blocks that were taken back
    def _undo_removed_blocks(self) -> bool:
        """A block's hash covers all blocks before it: while the newest one we hold an event of is
        still there, so are the others."""
        with self.records.db.session() as s:
            held = s.execute(
                select(ChainEvent.block_number, ChainEvent.block_hash)
                .where(ChainEvent.deployment_id == self.records.id)
                .distinct()
                .order_by(ChainEvent.block_number.desc())
            )
            gone: int | None = None
            for number, block_hash in held:
                if self.client.block(number)[0] == block_hash:
                    break
                gone = number
            held.close()
            if gone is None:
                return False
            log.warning("the chain took blocks back", extra={"from_block": gone})
            rounds = set(
                s.scalars(
                    select(ChainEvent.chain_round_id).where(
                        ChainEvent.deployment_id == self.records.id,
                        ChainEvent.block_number >= gone,
                        ChainEvent.chain_round_id.is_not(None),
                    )
                )
            )
            s.execute(
                delete(ChainEvent).where(
                    ChainEvent.deployment_id == self.records.id, ChainEvent.block_number >= gone
                )
            )
            deployment = s.get(ChainDeployment, self.records.id)
            assert deployment is not None
            deployment.indexed_block = gone - 1
            s.flush()
            self._apply(s, {n for n in rounds if n is not None})
            return True

    def _open_again(self) -> bool:
        """Rounds that are settled here and not finished on the chain: the settler looks at them
        again and sends what is missing. Until then the signer's later transactions would wait
        behind the gap in its numbers. A round that nobody judged needs nothing more when its
        opening is gone as well."""
        with self.records.db.session() as s:
            rows = s.scalars(
                select(ChainRound).where(
                    ChainRound.deployment_id == self.records.id,
                    ChainRound.status == "settled",
                    ChainRound.chain_round_id.is_not(None),
                    func.coalesce(ChainRound.phase, "") != "finalized",
                )
            ).all()
            rows = [r for r in rows if r.phase is not None or r.verdict_table != NOT_JUDGED]
            for row in rows:
                log.warning(
                    "a settled round is not finished on the chain; it is open again",
                    extra={"run_id": row.run_id, "round": row.round_id},
                )
                row.status, row.outcome, row.settled_utc = "open", None, None
                row.updated_utc = utcnow()
                announce_round(s, row)
        return bool(rows)

    # ------------------------------------------------------------- what the events mean
    def _apply(self, s: Session, numbers: Iterable[int]) -> None:
        """Write the phase, the deadlines and the report of these rounds from their events."""
        for number in sorted(numbers):
            events = list(
                s.scalars(
                    select(ChainEvent)
                    .where(
                        ChainEvent.deployment_id == self.records.id,
                        ChainEvent.chain_round_id == number,
                    )
                    .order_by(ChainEvent.block_number, ChainEvent.log_index)
                )
            )
            row = self._row(s, number) or self._by_name(s, number, events)
            if row is None:
                continue  # a round that somebody else opened on the same contracts
            for name, value in read_round(events, self._report_window()).items():
                setattr(row, name, value)
            row.updated_utc = utcnow()
            announce_round(s, row)

    def _report_window(self) -> int:
        return int(self.records.deployment.parameters["report_window_s"])

    def _row(self, s: Session, number: int) -> ChainRound | None:
        return s.scalars(
            select(ChainRound).where(
                ChainRound.deployment_id == self.records.id, ChainRound.chain_round_id == number
            )
        ).one_or_none()

    def _by_name(self, s: Session, number: int, events: list[ChainEvent]) -> ChainRound | None:
        """The round's row before it knows its number: the transaction that opened the round was
        mined, and the bridge was stopped before it wrote the number down."""
        name = next((e.args["modelVersion"] for e in events if e.name == "RoundCreated"), None)
        row = s.scalars(
            select(ChainRound).where(
                ChainRound.deployment_id == self.records.id,
                ChainRound.model_version == name,
                ChainRound.chain_round_id.is_(None),
            )
        ).one_or_none()
        if row is not None:
            row.chain_round_id = number
            if row.status == "queued":
                row.status = "open"
        return row


def read_round(events: list[ChainEvent], report_window_s: int) -> dict[str, Any]:
    """The columns of ``chain_rounds`` that say what the chain said, from the round's events.

    ``phase`` follows the contract: it stays ``commit`` until the first reveal, also when the time
    to commit is over. The console adds what the deadlines say."""
    out: dict[str, Any] = dict.fromkeys(
        (
            "phase",
            "commit_deadline_utc",
            "reveal_deadline_utc",
            "report_deadline_utc",
            "dispute_deadline_utc",
            "appeal_deadline_utc",
            "report_hash",
            "report_status",
            "merged_uri",
            "burned",
            "redistributed",
        )
    )
    for e in events:
        a = e.args
        if e.name == "RoundCreated":
            reveal = int(a["revealDeadline"])
            out["phase"] = "commit"
            out["commit_deadline_utc"] = _utc(int(a["commitDeadline"]))
            out["reveal_deadline_utc"] = _utc(reveal)
            out["report_deadline_utc"] = _utc(reveal + report_window_s)
        elif e.name == "UpdateRevealed":
            out["phase"] = "reveal"
        elif e.name == "AnomalyReportProposed":
            out["phase"] = "verifying"
            out["report_status"] = "proposed"
            out["report_hash"] = a["metricsHash"]
            out["dispute_deadline_utc"] = _utc(int(a["disputeDeadline"]))
        elif e.name == "AnomalyReportAppealed":
            out["report_status"] = "appealed"
            out["appeal_deadline_utc"] = _utc(int(a["appealDeadline"]))
        elif e.name == "AppealResolved":
            out["report_status"] = "cancelled" if a["upheld"] else "proposed"
        elif e.name == "ReportCancelled":
            out["report_status"] = "cancelled"
        elif e.name == "SlashingFinalized":
            out["report_status"] = "executed"
            out["burned"], out["redistributed"] = a["burned"], a["redistributed"]
        elif e.name == "RoundFinalized":
            out["phase"] = "finalized"
            out["merged_uri"] = a["aggregatedModelCID"] or None
    return out


def _utc(seconds: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(seconds, dt.UTC)
