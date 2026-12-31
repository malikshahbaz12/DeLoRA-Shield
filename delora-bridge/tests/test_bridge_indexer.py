"""P5-04: the contracts' events in the database: confirmed ones only, each once, and taken out
again when the chain takes their block back. The names and arguments are those of the contracts."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from fake_chain import T0, FakeChain
from sqlalchemy import select

from delora_api.db.models import BridgeEvent, ChainEvent, ChainRound
from delora_bridge.indexer import CHUNK, Indexer
from delora_bridge.records import Records
from delora_bridge.verdicts import RoundFacts

RUN = "lab--one"
COORDINATOR, ENGINE, VAULT = "RoundCoordinator", "SlashingEngine", "StakingVault"
HASH = "0x" + "ab" * 32


def _facts(round_id: str = "round-000") -> RoundFacts:
    return RoundFacts(RUN, round_id, Path("nowhere"), "cd" * 32, (), '{"clients":[]}')


def _open(records: Records, number: int = 1, round_id: str = "round-000") -> None:
    row = records.queue(_facts(round_id))
    records.update_round(row.id, tell=False, chain_round_id=number, status="open")


def _row(records: Records, round_id: str = "round-000") -> ChainRound:
    row = records.round(RUN, round_id)
    assert row is not None
    return row


def _events(records: Records) -> list[ChainEvent]:
    with records.db.session() as s:
        return list(s.scalars(select(ChainEvent).order_by(ChainEvent.id)))


def _told(records: Records, type_: str) -> list[dict[str, Any]]:
    with records.db.session() as s:
        rows = s.scalars(
            select(BridgeEvent).where(BridgeEvent.type == type_).order_by(BridgeEvent.id)
        )
        return [r.payload for r in rows]


def _at(seconds: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(seconds, dt.UTC)


def _created(chain: FakeChain, number: int = 1, name: str = "a round") -> None:
    chain.emit(
        COORDINATOR,
        "RoundCreated",
        roundId=number,
        modelVersion=name,
        commitDeadline=T0 + 120,
        revealDeadline=T0 + 240,
    )


# ---------------------------------------------------------------- reading


def test_an_event_counts_after_its_confirmations(chain: FakeChain, records: Records) -> None:
    indexer = Indexer(chain, records, 3)  # type: ignore[arg-type]
    _open(records)
    _created(chain)
    assert indexer.poll() is False
    chain.mine()
    assert indexer.poll() is False and _events(records) == []
    chain.mine()
    assert indexer.poll() is True
    (event,) = _events(records)
    assert (event.name, event.block_number, event.chain_round_id) == ("RoundCreated", 1, 1)
    assert event.args["commitDeadline"] == str(T0 + 120) and event.block_time_utc == _at(T0 + 1)


def test_every_event_is_written_once_also_after_a_restart(
    chain: FakeChain, records: Records
) -> None:
    _open(records)
    _created(chain)
    assert Indexer(chain, records, 1).poll() is True  # type: ignore[arg-type]
    chain.emit(COORDINATOR, "CommitmentRecorded", roundId=1, client="0xc", commitmentHash=HASH)
    again = Indexer(chain, records, 1)  # type: ignore[arg-type]
    assert again.poll() is True and again.poll() is False
    assert [e.name for e in _events(records)] == ["RoundCreated", "CommitmentRecorded"]


def test_a_long_way_back_is_read_in_parts(chain: FakeChain, records: Records) -> None:
    """Providers refuse a request over too many blocks."""
    for _ in range(2 * CHUNK + 500):
        chain.mine()
    Indexer(chain, records, 1).poll()  # type: ignore[arg-type]
    assert chain.asked == [(0, CHUNK - 1), (CHUNK, 2 * CHUNK - 1), (2 * CHUNK, 2 * CHUNK + 500)]


# ---------------------------------------------------------------- what the events mean


def test_a_round_follows_its_events(chain: FakeChain, records: Records) -> None:
    """From the commitments over an appeal that is rejected to the slash (ADR-020)."""
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    _open(records)

    def after(contract: str, name: str, **args: Any) -> ChainRound:
        chain.emit(contract, name, roundId=1, **args)
        assert indexer.poll() is True
        return _row(records)

    _created(chain)
    indexer.poll()
    row = _row(records)
    assert row.phase == "commit" and row.commit_deadline_utc == _at(T0 + 120)
    assert row.reveal_deadline_utc == _at(T0 + 240)
    assert row.report_deadline_utc == _at(T0 + 240 + 3600)

    row = after(COORDINATOR, "CommitmentRecorded", client="0xc", commitmentHash=HASH)
    assert row.phase == "commit"
    row = after(COORDINATOR, "UpdateRevealed", client="0xc", payloadHash=HASH, artifactURI="")
    assert row.phase == "reveal"
    row = after(
        ENGINE,
        "AnomalyReportProposed",
        reporter="0xr",
        metricsHash=HASH,
        disputeDeadline=T0 + 9000,
        maliciousNodes=["0xc"],
    )
    assert (row.phase, row.report_status, row.report_hash) == ("verifying", "proposed", HASH)
    assert row.dispute_deadline_utc == _at(T0 + 9000)
    row = after(
        ENGINE, "AnomalyReportAppealed", appellant="0xc", appealDeadline=T0 + 9900, reason="no"
    )
    assert row.report_status == "appealed" and row.appeal_deadline_utc == _at(T0 + 9900)
    assert after(ENGINE, "AppealResolved", upheld=False).report_status == "proposed"
    row = after(ENGINE, "SlashingFinalized", slashedNodes=1, burned=51, redistributed=49)
    assert (row.report_status, row.burned, row.redistributed) == ("executed", "51", "49")
    row = after(COORDINATOR, "RoundFinalized", aggregatedModelCID="sha256:12")
    assert (row.phase, row.merged_uri) == ("finalized", "sha256:12")

    phases = [p["phase"] for p in _told(records, "chain.round.updated")]
    assert phases[0] == "queued" and phases[-1] == "finalized"
    assert "reveal" in phases and "verifying" in phases


@pytest.mark.parametrize(
    ("name", "args"), [("AppealResolved", {"upheld": True}), ("ReportCancelled", {})]
)
def test_a_report_that_was_cancelled(
    chain: FakeChain, records: Records, name: str, args: dict[str, Any]
) -> None:
    _open(records)
    _created(chain)
    chain.emit(
        ENGINE,
        "AnomalyReportProposed",
        roundId=1,
        reporter="0xr",
        metricsHash=HASH,
        disputeDeadline=T0 + 9000,
        maliciousNodes=["0xc"],
    )
    chain.emit(ENGINE, name, roundId=1, **args)
    Indexer(chain, records, 1).poll()  # type: ignore[arg-type]
    row = _row(records)
    assert row.report_status == "cancelled" and row.burned is None


def test_a_slash_is_told_once_with_its_numbers(chain: FakeChain, records: Records) -> None:
    _open(records)
    _created(chain)
    for who in ("0xc1", "0xc2"):
        chain.emit(VAULT, "StakeSlashed", roundId=1, attacker=who, confiscated=100)
    chain.emit(ENGINE, "SlashingFinalized", roundId=1, slashedNodes=2, burned=101, redistributed=99)
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    indexer.poll()
    indexer.poll()
    assert _told(records, "chain.slash.executed") == [
        {
            "run_id": RUN,
            "round_id": "round-000",
            "attackers": 2,
            "burned": "101",
            "redistributed": "99",
        }
    ]


def test_a_round_is_found_by_its_name_when_its_number_was_not_written_down(
    chain: FakeChain, records: Records
) -> None:
    """The bridge was stopped between opening the round and noting its number."""
    records.queue(_facts())
    _created(chain, number=5, name=_facts().model_version)
    Indexer(chain, records, 1).poll()  # type: ignore[arg-type]
    row = _row(records)
    assert (row.chain_round_id, row.status, row.phase) == (5, "open", "commit")


def test_a_round_of_somebody_else_changes_nothing_of_ours(
    chain: FakeChain, records: Records
) -> None:
    records.queue(_facts())
    _created(chain, number=1, name="another run")
    Indexer(chain, records, 1).poll()  # type: ignore[arg-type]
    row = _row(records)
    assert (row.chain_round_id, row.status, row.phase) == (None, "queued", None)
    assert len(_events(records)) == 1


# ---------------------------------------------------------------- blocks that were taken back


def test_events_of_a_block_that_was_taken_back_go_away(chain: FakeChain, records: Records) -> None:
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    _open(records)
    _created(chain)
    second = chain.emit(
        COORDINATOR, "UpdateRevealed", roundId=1, client="0xc", payloadHash=HASH, artifactURI=""
    )
    indexer.poll()
    assert _row(records).phase == "reveal"

    chain.take_back(second)
    chain.emit(COORDINATOR, "CommitmentRecorded", roundId=1, client="0xc", commitmentHash=HASH)
    assert indexer.poll() is True
    assert [e.name for e in _events(records)] == ["RoundCreated", "CommitmentRecorded"]
    assert _row(records).phase == "commit"


def test_a_round_whose_opening_was_taken_back_has_no_phase(
    chain: FakeChain, records: Records
) -> None:
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    _open(records)
    _created(chain)
    indexer.poll()
    chain.take_back(1)
    chain.mine()
    assert indexer.poll() is True
    row = _row(records)
    assert _events(records) == [] and (row.phase, row.commit_deadline_utc) == (None, None)


def _settled(chain: FakeChain, records: Records, indexer: Indexer) -> int:
    """A round from its opening to its end; the block of its end."""
    _open(records)
    _created(chain)
    end = chain.emit(COORDINATOR, "RoundFinalized", roundId=1, aggregatedModelCID="")
    indexer.poll()
    records.update_round(_row(records).id, status="settled", outcome="clean", settled_utc=_at(T0))
    chain.mine()
    assert indexer.poll() is False and _row(records).status == "settled"  # nothing was lost
    return end


def _says(records: Records) -> tuple[object, ...]:
    row = _row(records)
    return row.status, row.phase, row.outcome, row.settled_utc


def test_a_settled_round_that_lost_its_end_is_open_again(
    chain: FakeChain, records: Records
) -> None:
    """Otherwise nobody would look at it, and what the chain forgot is never sent again (F66)."""
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    chain.take_back(_settled(chain, records, indexer))
    assert indexer.poll() is True
    assert _says(records) == ("open", "commit", None, None)


def test_a_settled_round_whose_end_came_in_another_block_stays_settled(
    chain: FakeChain, records: Records
) -> None:
    indexer = Indexer(chain, records, 1)  # type: ignore[arg-type]
    chain.take_back(_settled(chain, records, indexer))
    chain.mine()
    chain.emit(COORDINATOR, "RoundFinalized", roundId=1, aggregatedModelCID="")
    assert indexer.poll() is True
    assert _says(records) == ("settled", "finalized", "clean", _at(T0))


def test_a_new_connection_finds_what_an_older_bridge_left_settled(
    chain: FakeChain, records: Records
) -> None:
    _settled(chain, records, Indexer(chain, records, 1))  # type: ignore[arg-type]
    records.update_round(_row(records).id, tell=False, phase="reveal")
    assert Indexer(chain, records, 1).poll() is True  # type: ignore[arg-type]
    assert _says(records) == ("open", "reveal", None, None)


@pytest.mark.parametrize("number", [None, 1])
def test_a_round_that_nobody_judged_and_that_is_not_on_the_chain_stays_closed(
    chain: FakeChain, records: Records, number: int | None
) -> None:
    row = records.announce_open(RUN, "round-000", "a round")
    changes = {"status": "settled", "outcome": "clean", "chain_round_id": number}
    records.update_round(row.id, tell=False, **changes)
    assert Indexer(chain, records, 1).poll() is False  # type: ignore[arg-type]
    assert _row(records).status == "settled"
