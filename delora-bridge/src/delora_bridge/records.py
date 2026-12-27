"""What the bridge keeps in the database (migration 0005), for one deployment.

``chain_rounds`` and ``chain_steps`` say what the bridge does, ``chain_events`` what the chain said.
The API reads all of it and shows it; ``bridge_events`` tells it when something changed.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from delora_api import settlement
from delora_api.db import Database, utcnow
from delora_api.db.models import (
    BridgeEvent,
    ChainAttachment,
    ChainDeployment,
    ChainRound,
    ChainStep,
    ChainWallet,
    LiveNode,
    LiveRun,
    ReportCase,
    ReportVote,
)
from delora_api.live.service import LIVE_DIR
from delora_bridge.chain_client import Council, Deployment
from delora_bridge.verdicts import RoundFacts, table_hash

ROUND_UPDATED = "chain.round.updated"
SLASH_EXECUTED = "chain.slash.executed"
STATUS_CHANGED = "chain.status.changed"
#: A run that was detached by hand stays on the list, or it would be attached again by itself.
DETACHED = "off"
#: The table of a round that was opened on the chain before it is judged (ADR-025).
NOT_JUDGED = '{"clients":[],"note":"not judged yet"}'


@dataclass(frozen=True)
class StepKey:
    """One transaction the bridge owes: the unique key of ``chain_steps``."""

    run_id: str
    round_id: str
    step: str
    client_id: str = ""

    def __str__(self) -> str:
        return " ".join(p for p in (self.run_id, self.round_id, self.step, self.client_id) if p)


def announce(
    s: Session, type_: str, run_id: str | None, round_id: str | None, payload: dict[str, Any]
) -> None:
    """Tell the consoles, once this transaction is written."""
    s.add(BridgeEvent(type=type_, experiment=run_id, round=round_id, payload=payload))


def announce_round(s: Session, row: ChainRound) -> None:
    announce(
        s,
        ROUND_UPDATED,
        row.run_id,
        row.round_id,
        {"run_id": row.run_id, "round_id": row.round_id, "phase": row.phase or row.status},
    )


class Records:
    def __init__(self, db: Database, deployment: Deployment) -> None:
        self.db = db
        self.deployment = deployment
        self.id = deployment.id

    # ------------------------------------------------------------- the deployment
    def seen(self) -> dt.datetime:
        """Note that these contracts are the present ones. Returns when they were first seen."""
        d = self.deployment
        with self.db.session() as s:
            row = s.get(ChainDeployment, d.id)
            if row is None:
                row = ChainDeployment(
                    id=d.id,
                    chain_id=d.chain_id,
                    genesis_hash=d.genesis_hash,
                    contracts=d.contracts,
                    roles=d.roles,
                    parameters=d.parameters,
                    first_block=d.first_block,
                    first_seen_utc=utcnow(),
                )
                s.add(row)
            row.last_seen_utc = utcnow()
            row.roles, row.parameters = d.roles, d.parameters  # an owner may change them
            return row.first_seen_utc

    # ------------------------------------------------------------- attached runs
    def attach(self, run_id: str, source: str, first_round: str | None = None) -> bool:
        """Settle the finished rounds of a run, now and later. False when it is attached already."""
        with self.db.session() as s:
            row = self._attachment(s, run_id)
            if row is None:
                s.add(
                    ChainAttachment(
                        deployment_id=self.id,
                        run_id=run_id,
                        source=source,
                        first_round=first_round,
                    )
                )
                return True
            if row.source != DETACHED:
                return False
            row.source, row.first_round, row.problem = source, first_round, None
            return True

    def detach(self, run_id: str) -> bool:
        with self.db.session() as s:
            row = self._attachment(s, run_id)
            if row is None or row.source == DETACHED:
                return False
            row.source = DETACHED
            return True

    def attachments(self) -> list[ChainAttachment]:
        with self.db.session() as s:
            return list(
                s.scalars(
                    select(ChainAttachment)
                    .where(
                        ChainAttachment.deployment_id == self.id,
                        ChainAttachment.source != DETACHED,
                    )
                    .order_by(ChainAttachment.id)
                )
            )

    def known_runs(self) -> set[str]:
        """Runs that were attached once, those detached by hand included."""
        with self.db.session() as s:
            return set(
                s.scalars(
                    select(ChainAttachment.run_id).where(ChainAttachment.deployment_id == self.id)
                )
            )

    def detached(self) -> set[str]:
        with self.db.session() as s:
            return set(s.scalars(settlement.detached_runs(self.id)))

    def set_problem(self, run_id: str, problem: str | None) -> None:
        with self.db.session() as s:
            row = self._attachment(s, run_id)
            if row is not None and row.problem != problem:
                row.problem = problem

    def _attachment(self, s: Session, run_id: str) -> ChainAttachment | None:
        return s.scalars(
            select(ChainAttachment).where(
                ChainAttachment.deployment_id == self.id, ChainAttachment.run_id == run_id
            )
        ).one_or_none()

    # ------------------------------------------------------------- wallets
    def add_wallets(self, run_id: str, addresses: dict[str, str]) -> list[str]:
        """Remember the wallets of a run's clients. Returns the clients that are known already with
        another wallet than this one."""
        with self.db.session() as s:
            known = {
                w.client_id: w.address
                for w in s.scalars(
                    select(ChainWallet).where(
                        ChainWallet.deployment_id == self.id, ChainWallet.run_id == run_id
                    )
                )
            }
            for client_id, address in addresses.items():
                if client_id not in known:
                    s.add(
                        ChainWallet(
                            deployment_id=self.id,
                            run_id=run_id,
                            client_id=client_id,
                            address=address,
                        )
                    )
        return sorted(c for c, address in addresses.items() if known.get(c, address) != address)

    def own_wallets(self, run_id: str) -> dict[str, str] | None:
        """Client -> address when the nodes of this live run hold their wallets (ADR-025), else
        None. A node whose key was withdrawn is still in it: it may have committed."""
        with self.db.session() as s:
            run = s.get(LiveRun, run_id.removeprefix(f"{LIVE_DIR}--"))
            if run is None or not run.own_wallets or not run_id.startswith(f"{LIVE_DIR}--"):
                return None
            rows = s.execute(
                select(LiveNode.node_id, LiveNode.address).where(
                    LiveNode.run_id == run.id, LiveNode.address.is_not(None)
                )
            )
            return {n: str(a) for n, a in rows}

    # ------------------------------------------------------------- rounds
    def round(self, run_id: str, round_id: str) -> ChainRound | None:
        with self.db.session() as s:
            return self._round(s, run_id, round_id)

    def round_by_number(self, number: int) -> ChainRound | None:
        with self.db.session() as s:
            return s.scalars(
                select(ChainRound).where(
                    ChainRound.deployment_id == self.id, ChainRound.chain_round_id == number
                )
            ).one_or_none()

    def rounds(self, run_id: str | None = None) -> list[ChainRound]:
        query = select(ChainRound).where(ChainRound.deployment_id == self.id)
        if run_id is not None:
            query = query.where(ChainRound.run_id == run_id)
        with self.db.session() as s:
            return list(s.scalars(query.order_by(ChainRound.run_id, ChainRound.round_id)))

    def round_states(self, run_id: str) -> dict[str, str]:
        """Round id -> status, for the rounds of a run that are on the list."""
        with self.db.session() as s:
            rows = s.execute(
                select(ChainRound.round_id, ChainRound.status).where(
                    ChainRound.deployment_id == self.id, ChainRound.run_id == run_id
                )
            ).all()
        return {r.round_id: r.status for r in rows}

    def open_runs(self) -> set[str]:
        """Runs with a round that was started on the chain and is not settled."""
        with self.db.session() as s:
            return set(
                s.scalars(
                    select(ChainRound.run_id).where(
                        ChainRound.deployment_id == self.id, ChainRound.status == "open"
                    )
                )
            )

    def numbers(self) -> set[int]:
        """The chain's numbers of the rounds that are ours."""
        with self.db.session() as s:
            found = s.scalars(
                select(ChainRound.chain_round_id).where(
                    ChainRound.deployment_id == self.id, ChainRound.chain_round_id.is_not(None)
                )
            )
            return {n for n in found if n is not None}

    def queue(self, facts: RoundFacts) -> ChainRound:
        """Put a finished round on the list, with the evidence as it is now."""
        with self.db.session() as s:
            row = self._round(s, facts.run_id, facts.round_id)
            if row is not None and row.verdict_table == NOT_JUDGED:
                row.verdict_table, row.table_hash = facts.table, facts.table_hash
                s.flush()
                announce_round(s, row)
            if row is None:
                row = ChainRound(
                    deployment_id=self.id,
                    run_id=facts.run_id,
                    round_id=facts.round_id,
                    model_version=facts.model_version,
                    status="queued",
                    verdict_table=facts.table,
                    table_hash=facts.table_hash,
                )
                s.add(row)
                s.flush()
                announce_round(s, row)
            return row

    def announce_open(self, run_id: str, round_id: str, name: str) -> ChainRound:
        """Put a round on the list that is not judged yet (ADR-025)."""
        with self.db.session() as s:
            row = self._round(s, run_id, round_id)
            if row is None:
                row = ChainRound(
                    deployment_id=self.id,
                    run_id=run_id,
                    round_id=round_id,
                    model_version=name,
                    status="queued",
                    verdict_table=NOT_JUDGED,
                    table_hash=table_hash(NOT_JUDGED),
                )
                s.add(row)
                s.flush()
                announce_round(s, row)
            return row

    # ------------------------------------------------------------- the validators (ADR-026)
    def ask_validators(
        self, row: ChainRound, council: Council, nodes: list[str], uri: str
    ) -> tuple[dict[str, str], int]:
        """Put a report before the validators. Returns who signed it, and how many refused."""
        want = {
            "chain_id": self.deployment.chain_id,
            "council": council.address,
            "number": row.chain_round_id,
            "metrics_hash": row.table_hash,
            "nodes": nodes,
            "uri": uri,
        }
        with self.db.session() as s:
            case = s.scalar(select(ReportCase).where(ReportCase.chain_round == row.id))
            if case is not None and any(getattr(case, k) != v for k, v in want.items()):
                s.delete(case)  # they signed something else than what would be sent now
                s.flush()
                case = None
            if case is None:
                s.add(ReportCase(chain_round=row.id, needed=council.needed, open=True, **want))
                announce_round(s, row)
                return {}, 0
            votes = s.scalars(select(ReportVote).where(ReportVote.case_id == case.id)).all()
            ours = [v for v in votes if v.validator in council.members]
            signed = {v.validator: v.signature for v in ours if v.agrees and v.signature}
            refused = sum(not v.agrees for v in ours)
            decided = (
                len(signed) >= council.needed or len(council.members) - refused < council.needed
            )
            if decided and case.open:
                case.open = False
                announce_round(s, row)
            return signed, refused

    def close_case(self, row_id: int) -> None:
        with self.db.session() as s:
            s.execute(update(ReportCase).where(ReportCase.chain_round == row_id).values(open=False))

    def update_round(self, row_id: int, *, tell: bool = True, **changes: Any) -> None:
        with self.db.session() as s:
            row = s.get(ChainRound, row_id)
            assert row is not None
            if all(getattr(row, k) == v for k, v in changes.items()):
                return
            for name, value in changes.items():
                setattr(row, name, value)
            row.updated_utc = utcnow()
            if tell:
                announce_round(s, row)

    def _round(self, s: Session, run_id: str, round_id: str) -> ChainRound | None:
        return s.scalars(
            select(ChainRound).where(
                ChainRound.deployment_id == self.id,
                ChainRound.run_id == run_id,
                ChainRound.round_id == round_id,
            )
        ).one_or_none()

    # ------------------------------------------------------------- steps
    def step(self, key: StepKey) -> ChainStep:
        """The line of a step; a new one when it is looked at for the first time."""
        found = self.find_step(key)
        if found is not None:
            return found
        try:
            with self.db.session() as s:
                row = ChainStep(
                    deployment_id=self.id,
                    run_id=key.run_id,
                    round_id=key.round_id,
                    step=key.step,
                    client_id=key.client_id,
                    status="pending",
                    earlier_tx=[],
                    attempts=0,
                )
                s.add(row)
                s.flush()
                return row
        except IntegrityError:  # another process (a command) was faster
            found = self.find_step(key)
            assert found is not None
            return found

    def find_step(self, key: StepKey) -> ChainStep | None:
        """The line of a step, if there is one."""
        with self.db.session() as s:
            return s.scalars(
                select(ChainStep).where(
                    ChainStep.deployment_id == self.id,
                    ChainStep.run_id == key.run_id,
                    ChainStep.round_id == key.round_id,
                    ChainStep.step == key.step,
                    ChainStep.client_id == key.client_id,
                )
            ).one_or_none()

    def update_step(self, row: ChainStep, **changes: Any) -> None:
        """Write to the database and to ``row``, which the caller goes on with."""
        changes["updated_utc"] = utcnow()
        with self.db.session() as s:
            s.execute(update(ChainStep).where(ChainStep.id == row.id).values(**changes))
        for name, value in changes.items():
            setattr(row, name, value)

    def open_steps(self) -> list[ChainStep]:
        """What is owed and not done, for a person to look at (``settlement.open_steps``)."""
        with self.db.session() as s:
            return list(s.scalars(settlement.open_steps(self.id).order_by(ChainStep.id)))

    def retry(self, run_id: str, round_id: str | None = None) -> int:
        """Let parked steps start again (`delora-bridge retry`). Returns how many there were."""
        with self.db.session() as s:
            n = 0
            for step in s.scalars(
                settlement.open_steps(self.id).where(
                    ChainStep.run_id == run_id, ChainStep.status == "failed"
                )
            ):
                if round_id is None or step.round_id in ("", round_id):
                    step.status, step.attempts, step.earlier_tx = "pending", 0, []
                    step.tx_hash = step.nonce = step.error = step.next_try_utc = None
                    step.updated_utc = utcnow()
                    n += 1
            for row in s.scalars(
                select(ChainRound).where(
                    ChainRound.deployment_id == self.id,
                    ChainRound.run_id == run_id,
                    ChainRound.status == "failed",
                )
            ):
                if round_id is None or row.round_id == round_id:
                    row.status = "open" if row.chain_round_id is not None else "queued"
                    row.error, row.updated_utc = None, utcnow()
                    announce_round(s, row)
                    n += 1
        return n
