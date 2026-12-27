"""What the bridge and the contracts did with the rounds (IF-API-25, P5-07). Read only.

The bridge (``delora_bridge``) writes its tables: which rounds it settles, what it sent, and the
contracts' events once they are confirmed. This module only reads them. It asks no chain and holds
no key. Phases, commitments, reveals and stakes come from the events, never from what the bridge
meant to do. Shown is the deployment that was seen last: a local chain that was started from zero
is another one, and what was on the old one is gone.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from typing import Any, cast

from sqlalchemy import ColumnElement, Row, Select, and_, exists, func, or_, select
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from delora_api.db import Database, utcnow
from delora_api.db.coltypes import iso
from delora_api.db.models import (
    BridgeEvent,
    ChainAttachment,
    ChainBridge,
    ChainDeployment,
    ChainEvent,
    ChainRound,
    ChainStep,
    ChainWallet,
    LiveRun,
    ReportCase,
    ReportVote,
    Validator,
)
from delora_api.events.broadcaster import PUBLIC_TYPES, Broadcaster
from delora_api.problems import ProblemError
from delora_api.schemas import (
    ChainBridgeState,
    ChainClientRow,
    ChainClientState,
    ChainEventRow,
    ChainEvidence,
    ChainRoundDetail,
    ChainRoundPage,
    ChainRoundRow,
    ChainRules,
    ChainRun,
    ChainSlash,
    ChainSlashes,
    ChainStepRow,
    ChainVote,
    ChainVotes,
    RunStake,
    StakeChange,
)
from delora_common.logging_utils import get_logger

log = get_logger("api.settlement")

MAX_LIMIT = 200
WEI = 10**18
#: A bridge without a heartbeat for this long is not running (``delora_bridge.bridge.STALE_S``).
BRIDGE_STALE_S = 30.0
#: The field of an event that names the client it is about.
_ABOUT = ("client", "node", "attacker", "appellant")
_COUNTED = {
    "CommitmentRecorded": "committed",
    "UpdateRevealed": "revealed",
    "MissingRevealMarked": "missing",
    "StakeSlashed": "slashed",
}
_REPORT = "AnomalyReportProposed"
STAKE_EVENTS = ("StakeDeposited", "StakeWithdrawn", "StakeSlashed", "RewardCredited")
_OF_A_SLASH = ("StakeSlashed", "RewardCredited", "SlashSettled")
#: ``about`` inside the database. The events of a network only grow, so whoever asks about some
#: addresses lets the database choose, and gets no others.
WHOM: ColumnElement[str] = func.coalesce(*(ChainEvent.args[k].as_string() for k in _ABOUT))
IN_ORDER = (ChainEvent.block_number, ChainEvent.log_index)


def dlora(wei: int | str) -> str:
    """An amount of the token as a decimal number: exact, and without trailing zeros."""
    whole, rest = divmod(int(wei), WEI)
    return f"{whole}.{rest:018d}".rstrip("0").rstrip(".")


def _optional(wei: str | None) -> str | None:
    return None if wei is None else dlora(wei)


def _utc(value: dt.datetime) -> str:
    return cast(str, iso(value))


# ---------------------------------------------------------------- what is owed


def detached_runs(deployment_id: str) -> Select[str]:
    """Runs that a person took off the list. Nothing is sent for them, and nobody has to act."""
    return select(ChainAttachment.run_id).where(
        ChainAttachment.deployment_id == deployment_id, ChainAttachment.source == "off"
    )


def open_steps(deployment_id: str) -> Select[ChainStep]:
    """The transactions that are owed and not done: of attached runs, and of no round that is over.
    A step that a round ended without stays in the table as it was."""
    over = exists().where(
        ChainRound.deployment_id == ChainStep.deployment_id,
        ChainRound.run_id == ChainStep.run_id,
        ChainRound.round_id == ChainStep.round_id,
        ChainRound.status == "settled",
    )
    return select(ChainStep).where(
        ChainStep.deployment_id == deployment_id,
        ChainStep.status != "confirmed",
        ChainStep.run_id.not_in(detached_runs(deployment_id)),
        ~over,
    )


# ---------------------------------------------------------------- the deployment and the bridge


def latest(db: Database) -> ChainDeployment | None:
    """The contracts that were seen last; None before any were, or before the tables exist."""
    try:
        with db.reading() as s:
            return s.scalars(
                select(ChainDeployment).order_by(ChainDeployment.last_seen_utc.desc()).limit(1)
            ).first()
    except DatabaseError:
        return None


def rules(d: ChainDeployment) -> ChainRules:
    p = d.parameters
    return ChainRules(
        minimum_stake=dlora(p["minimum_stake_wei"]),
        max_participants=p["max_participants"],
        report_window_s=p["report_window_s"],
        dispute_window_s=p["dispute_window_s"],
        appeal_window_s=p["appeal_window_s"],
        operator=d.roles["operator"],
        reporter=d.roles["reporter"],
        arbiter=d.roles["arbiter"],
    )


def bridge(db: Database) -> ChainBridgeState | None:
    """The bridge that works, or the one that worked last."""
    try:
        with db.reading() as s:
            row = s.scalars(
                select(ChainBridge)
                .order_by(ChainBridge.slot.is_(None), ChainBridge.heartbeat_utc.desc())
                .limit(1)
            ).first()
    except DatabaseError:
        return None
    if row is None:
        return None
    quiet = (utcnow() - row.heartbeat_utc).total_seconds() > BRIDGE_STALE_S
    stopped = row.stopped_utc is not None or quiet
    return ChainBridgeState(
        state="stopped" if stopped else cast(Any, row.state),
        message=None if stopped else row.message,
        heartbeat_utc=_utc(row.heartbeat_utc),
        block_number=row.block_number,
        clock_offset_s=row.clock_offset_s,
        confirmations=row.settings["confirmations"],
        fast_forward=row.settings["fast_forward"],
        auto_attach=row.settings["auto_attach"],
        store=row.settings["store"],
    )


# ---------------------------------------------------------------- rounds


def _counts(s: Session, deployment_id: str, numbers: Iterable[int]) -> dict[int, dict[str, int]]:
    """Round number -> how many clients committed, revealed, did not reveal, were reported and
    were slashed."""
    in_rounds = (
        ChainEvent.deployment_id == deployment_id,
        ChainEvent.chain_round_id.in_(list(numbers)),
    )
    out: dict[int, dict[str, int]] = defaultdict(dict)
    rows = s.execute(
        select(ChainEvent.chain_round_id, ChainEvent.name, func.count())
        .where(*in_rounds, ChainEvent.name.in_(_COUNTED))
        .group_by(ChainEvent.chain_round_id, ChainEvent.name)
    ).all()
    for number, name, n in rows:
        if number is not None:
            out[number][_COUNTED[name]] = n
    for report in s.scalars(select(ChainEvent).where(*in_rounds, ChainEvent.name == _REPORT)):
        if report.chain_round_id is not None:
            out[report.chain_round_id]["reported"] = len(report.args["maliciousNodes"])
    return out


def _table_clients(row: ChainRound) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], json.loads(row.verdict_table)["clients"])


def _row(r: ChainRound, counts: dict[str, int]) -> dict[str, Any]:
    return {
        "run_id": r.run_id,
        "round_id": r.round_id,
        "number": r.chain_round_id,
        "status": r.status,
        "phase": r.phase,
        "outcome": r.outcome,
        "report_status": r.report_status,
        "clients": len(_table_clients(r)),
        **{name: counts.get(name, 0) for name in ("reported", *_COUNTED.values())},
        "burned": _optional(r.burned),
        "redistributed": _optional(r.redistributed),
        "commit_deadline_utc": iso(r.commit_deadline_utc),
        "reveal_deadline_utc": iso(r.reveal_deadline_utc),
        "report_deadline_utc": iso(r.report_deadline_utc),
        "dispute_deadline_utc": iso(r.dispute_deadline_utc),
        "appeal_deadline_utc": iso(r.appeal_deadline_utc),
        "error": r.error,
        "created_utc": iso(r.created_utc),
        "updated_utc": iso(r.updated_utc),
        "settled_utc": iso(r.settled_utc),
    }


def rounds(db: Database, run_id: str | None, cursor: int, limit: int) -> ChainRoundPage:
    d = latest(db)
    if d is None:
        return ChainRoundPage(
            items=[], total=0, settled=0, cursor=cursor, limit=limit, next_cursor=None, runs=[]
        )
    where = [ChainRound.deployment_id == d.id]
    if run_id is not None:
        where.append(ChainRound.run_id == run_id)
    with db.session() as s:
        count = select(func.count()).select_from(ChainRound).where(*where)
        total = s.scalar(count) or 0
        settled = s.scalar(count.where(ChainRound.status == "settled")) or 0
        found = list(
            s.scalars(
                select(ChainRound)
                .where(*where)
                .order_by(ChainRound.id.desc())
                .offset(cursor)
                .limit(limit)
            )
        )
        counts = _counts(s, d.id, [r.chain_round_id for r in found if r.chain_round_id is not None])
        attached = select(ChainAttachment).where(
            ChainAttachment.deployment_id == d.id, ChainAttachment.source != "off"
        )
        if run_id is not None:
            attached = attached.where(ChainAttachment.run_id == run_id)
        runs = [
            ChainRun(
                run_id=a.run_id,
                attached_by=cast(Any, a.source),
                first_round=a.first_round,
                problem=a.problem,
            )
            for a in s.scalars(attached.order_by(ChainAttachment.id.desc()))
        ]
    end = cursor + len(found)
    return ChainRoundPage(
        items=[ChainRoundRow(**_row(r, counts.get(r.chain_round_id or -1, {}))) for r in found],
        total=total,
        settled=settled,
        cursor=cursor,
        limit=limit,
        next_cursor=end if end < total else None,
        runs=runs,
    )


def round_detail(db: Database, run_id: str, round_id: str) -> ChainRoundDetail:
    d = latest(db)
    missing = ProblemError(
        404, "chain-round-not-found", f"{run_id} {round_id} is not settled on these contracts"
    )
    if d is None:
        raise missing
    with db.session() as s:
        row = s.scalars(
            select(ChainRound).where(
                ChainRound.deployment_id == d.id,
                ChainRound.run_id == run_id,
                ChainRound.round_id == round_id,
            )
        ).one_or_none()
        if row is None:
            raise missing
        wallets = {
            w.address: w.client_id
            for w in s.scalars(
                select(ChainWallet).where(
                    ChainWallet.deployment_id == d.id, ChainWallet.run_id == run_id
                )
            )
        }
        events: list[ChainEvent] = []
        if row.chain_round_id is not None:
            events = list(
                s.scalars(
                    select(ChainEvent)
                    .where(
                        ChainEvent.deployment_id == d.id,
                        ChainEvent.chain_round_id == row.chain_round_id,
                    )
                    .order_by(ChainEvent.block_number, ChainEvent.log_index)
                )
            )
        shown = ChainStep.round_id == round_id
        if row.status != "settled":  # a stake that was not paid in holds up every open round
            shown = shown | ((ChainStep.round_id == "") & (ChainStep.status == "failed"))
        steps = list(
            s.scalars(
                select(ChainStep)
                .where(ChainStep.deployment_id == d.id, ChainStep.run_id == run_id, shown)
                .order_by(ChainStep.id)
            )
        )
        counts = (
            {}
            if row.chain_round_id is None
            else _counts(s, d.id, [row.chain_round_id]).get(row.chain_round_id, {})
        )
        stakes = _stakes(s, row, events, wallets)
        votes = _votes(s, row)
        own = settles_itself(s, run_id)
    return ChainRoundDetail(
        **_row(row, counts),
        own_wallets=own,
        votes=votes,
        merged_uri=row.merged_uri,
        evidence=ChainEvidence(
            table=row.verdict_table,
            table_hash=row.table_hash,
            reported_hash=row.report_hash,
            sealed_hash=next(
                (e.args["tableHash"] for e in events if e.name == "RoundSealed"), None
            ),
        ),
        client_rows=_clients(row, events, wallets, stakes),
        events=[
            ChainEventRow(
                name=e.name,
                contract=e.contract,
                at_utc=_utc(e.block_time_utc),
                block_number=e.block_number,
                tx_hash=e.tx_hash,
                client_id=wallets.get(about(e)),
                args=e.args,
            )
            for e in events
        ],
        steps=[
            ChainStepRow(
                id=t.id,
                step=t.step,
                client_id=t.client_id or None,
                status=cast(Any, t.status),
                attempts=t.attempts,
                error=t.error,
                tx_hash=t.tx_hash,
                sent_utc=iso(t.sent_utc),
                gas_used=t.gas_used,
            )
            for t in steps
        ],
    )


def settles_itself(s: Session, run_id: str) -> bool:
    """A live run whose nodes hold their own wallets."""
    prefix = "live--"
    run = s.get(LiveRun, run_id.removeprefix(prefix)) if run_id.startswith(prefix) else None
    return run is not None and run.own_wallets


def _votes(s: Session, row: ChainRound) -> ChainVotes | None:
    case = s.scalar(select(ReportCase).where(ReportCase.chain_round == row.id))
    if case is None:
        return None
    rows = s.execute(
        select(ReportVote, Validator.name)
        .join(Validator, Validator.address == ReportVote.validator)
        .where(ReportVote.case_id == case.id)
        .order_by(ReportVote.id)
    )
    return ChainVotes(
        needed=case.needed,
        open=case.open,
        items=[
            ChainVote(
                validator=name,
                address=v.validator,
                agrees=v.agrees,
                note=v.note,
                voted_utc=_utc(v.voted_utc),
            )
            for v, name in rows
        ],
    )


def about(e: ChainEvent | Row[Any]) -> str:
    return next((str(e.args[k]) for k in _ABOUT if k in e.args), "")


def _stakes(
    s: Session, row: ChainRound, events: Sequence[ChainEvent], people: Collection[str]
) -> tuple[dict[str, int], dict[str, int]]:
    """Address -> its stake before and after what the round did to it, by the vault's events up to
    the last one of the round (all of them while it is open). Only for the addresses given."""
    query = select(ChainEvent.name, ChainEvent.args, ChainEvent.chain_round_id, *IN_ORDER).where(
        ChainEvent.deployment_id == row.deployment_id,
        ChainEvent.name.in_(STAKE_EVENTS),
        WHOM.in_(people),
    )
    closed = (events[-1].block_number, events[-1].log_index) if _is_closed(row, events) else None
    before: dict[str, int] = {}
    after: dict[str, int] = defaultdict(int)
    for e in s.execute(query.order_by(*IN_ORDER)):
        if closed is not None and (e.block_number, e.log_index) > closed:
            break
        address = about(e)
        if e.chain_round_id == row.chain_round_id and e.name in ("StakeSlashed", "RewardCredited"):
            before.setdefault(address, after[address])
        after[address] = stake_after(e, after[address])
    return {**after, **before}, dict(after)


def _is_closed(row: ChainRound, events: Sequence[ChainEvent]) -> bool:
    return row.phase == "finalized" and len(events) > 0


def _clients(
    row: ChainRound,
    events: Sequence[ChainEvent],
    wallets: dict[str, str],
    stakes: tuple[dict[str, int], dict[str, int]],
) -> list[ChainClientRow]:
    """Every client of the verdict table with what the chain says about it."""
    addresses = {client: address for address, client in wallets.items()}
    before, after = stakes
    closed = _is_closed(row, events)
    seen: dict[str, dict[str, ChainEvent]] = defaultdict(dict)
    reported = {a for e in events if e.name == _REPORT for a in e.args["maliciousNodes"]}
    for e in events:
        if (client := wallets.get(about(e))) is not None:
            seen[client][e.name] = e
    out = []
    for c in _table_clients(row):
        mine = seen.get(c["client_id"], {})
        reveal = mine.get("UpdateRevealed")
        commit = mine.get("CommitmentRecorded")
        slashed, gained = mine.get("StakeSlashed"), mine.get("RewardCredited")
        state: ChainClientState
        if slashed is not None:
            state = "slashed"
        elif "MissingRevealMarked" in mine:
            state = "missing"
        elif reveal is not None:
            state = "revealed"
        elif commit is not None:
            state = "committed"
        else:
            state = "waiting" if row.phase in (None, "commit") else "absent"
        address = addresses.get(c["client_id"], "")
        out.append(
            ChainClientRow(
                client_id=c["client_id"],
                address=address or None,
                verdict=c["verdict"],
                state=state,
                reported=address in reported,
                appealed="AnomalyReportAppealed" in mine,
                judged_sha256=c["file_sha256"],
                revealed_sha256=reveal.args["payloadHash"].removeprefix("0x") if reveal else None,
                artifact_uri=reveal.args["artifactURI"] or None if reveal else None,
                commit_tx=commit.tx_hash if commit else None,
                reveal_tx=reveal.tx_hash if reveal else None,
                lost=dlora(slashed.args["confiscated"]) if slashed else None,
                gained=dlora(gained.args["amount"]) if gained else None,
                stake_before=dlora(before[address]) if address in before else None,
                stake_after=dlora(after[address]) if closed and address in after else None,
            )
        )
    return out


# ---------------------------------------------------------------- slashes


def slashes(db: Database, run_id: str | None) -> ChainSlashes:
    """Every slash, or those of one run, with the stakes before and after it."""
    d = latest(db)
    return _no_slash() if d is None else _slashes(db, d.id, run_id)


def _no_slash() -> ChainSlashes:
    return ChainSlashes(items=[], confiscated="0", burned="0", redistributed="0")


def _slashes(db: Database, deployment_id: str, run_id: str | None) -> ChainSlashes:
    """From the vault's events in their order. For one run only its own slashes are looked at, and
    of the stakes only those of the clients whom they touched; most runs have none."""
    here = ChainEvent.deployment_id == deployment_id
    stakes: ColumnElement[bool] = ChainEvent.name.in_(STAKE_EVENTS)
    settled: ColumnElement[bool] = ChainEvent.name == "SlashSettled"
    with db.reading() as s:
        known = select(ChainRound.chain_round_id, ChainRound.run_id, ChainRound.round_id).where(
            ChainRound.deployment_id == deployment_id, ChainRound.chain_round_id.is_not(None)
        )
        owners = select(ChainWallet.run_id, ChainWallet.address, ChainWallet.client_id).where(
            ChainWallet.deployment_id == deployment_id
        )
        if run_id is not None:
            known = known.where(ChainRound.run_id == run_id)
            owners = owners.where(ChainWallet.run_id == run_id)
        rounds_ = {r.chain_round_id: (r.run_id, r.round_id) for r in s.execute(known)}
        if run_id is not None:
            in_run = ChainEvent.chain_round_id.in_(list(rounds_))
            touched = s.execute(
                select(ChainEvent.name, ChainEvent.args).where(
                    here, in_run, ChainEvent.name.in_(_OF_A_SLASH)
                )
            ).all()
            if not touched:
                return _no_slash()
            stakes = and_(stakes, WHOM.in_({about(e) for e in touched}))
            settled = and_(settled, in_run)
        events = s.execute(
            select(
                ChainEvent.name,
                ChainEvent.args,
                ChainEvent.chain_round_id,
                ChainEvent.block_number,
                ChainEvent.block_time_utc,
                ChainEvent.tx_hash,
            )
            .where(here, or_(stakes, settled))
            .order_by(*IN_ORDER)
        ).all()
        names = {(w.run_id, w.address): w.client_id for w in s.execute(owners)}
    items: list[ChainSlash] = []
    wei = {"confiscated": 0, "burned": 0, "redistributed": 0}
    staked: dict[str, int] = defaultdict(int)
    lost: list[StakeChange] = []
    gained: list[StakeChange] = []
    for e in events:
        run, round_id = rounds_.get(e.chain_round_id, (None, None))
        if e.name == "SlashSettled":
            items.append(
                ChainSlash(
                    run_id=run,
                    round_id=round_id,
                    number=int(e.args["roundId"]),
                    at_utc=_utc(e.block_time_utc),
                    block_number=e.block_number,
                    tx_hash=e.tx_hash,
                    attackers=lost,
                    honest=gained,
                    **{k: dlora(e.args[k]) for k in wei},
                )
            )
            for k in wei:
                wei[k] += int(e.args[k])
            lost, gained = [], []
            continue
        address = about(e)
        before = staked[address]
        staked[address] = after = stake_after(e, before)
        if run is None and run_id is not None:
            continue  # what happened to the same wallet in a round of another run
        change = StakeChange(
            # one wallet may take part in several runs, there under another name (ADR-025)
            client_id=None if run is None else names.get((run, address)),
            address=address,
            before=dlora(before),
            after=dlora(after),
        )
        if e.name == "StakeSlashed":
            lost.append(change)
        elif e.name == "RewardCredited":
            gained.append(change)
    return ChainSlashes(items=items[::-1], **{k: dlora(v) for k, v in wei.items()})


def stake_after(e: ChainEvent | Row[Any], before: int) -> int:
    if e.name == "StakeDeposited":
        return int(e.args["newBalance"])
    if e.name == "StakeWithdrawn":
        return int(e.args["remainingBalance"])
    if e.name == "StakeSlashed":
        return 0
    return before + int(e.args["amount"])


def run_stake(db: Database, run_id: str) -> RunStake | None:
    """For the attack monitor: what became of the stake of a run's clients."""
    d = latest(db)
    if d is None:
        return None
    with db.reading() as s:
        states = list(
            s.scalars(
                select(ChainRound.status).where(
                    ChainRound.deployment_id == d.id, ChainRound.run_id == run_id
                )
            )
        )
    if not states:
        return None
    found = _slashes(db, d.id, run_id)
    return RunStake(
        settled_rounds=states.count("settled"),
        rounds=len(states),
        lost={
            change.client_id: change.before
            for slash in found.items
            for change in slash.attackers
            if change.client_id is not None
        },
        confiscated=found.confiscated,
        burned=found.burned,
        redistributed=found.redistributed,
    )


# ---------------------------------------------------------------- events


async def relay(db: Database, events: Broadcaster, poll_s: float) -> None:
    """Publish the bridge's new rows to the WebSocket, in order, forever (as ``LabManager.relay``)."""

    def last_id() -> int:
        with db.session() as s:
            return s.scalar(select(func.max(BridgeEvent.id))) or 0

    def after(last: int) -> list[BridgeEvent]:
        with db.reading() as s:
            return list(
                s.scalars(
                    select(BridgeEvent)
                    .where(BridgeEvent.id > last)
                    .order_by(BridgeEvent.id)
                    .limit(500)
                )
            )

    while True:  # until the tables are there: made at the start, or by `db upgrade`
        try:
            last = await asyncio.to_thread(last_id)
            break
        except Exception:
            await asyncio.sleep(max(poll_s, 1.0))
    while True:
        try:
            rows = await asyncio.to_thread(after, last)
        except Exception:
            log.exception("reading the bridge's events failed")
            rows = []
        for ev in rows:
            if ev.type in PUBLIC_TYPES:
                events.publish(
                    cast(Any, ev.type),
                    experiment=ev.experiment,
                    round_id=ev.round,
                    payload=ev.payload,
                )
            last = ev.id
        if not rows:
            await asyncio.sleep(poll_s)
