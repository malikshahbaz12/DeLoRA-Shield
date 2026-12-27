"""A server that has run for months: what a page or a node asks about one run must not take longer
because of all the others. The bridge's events only grow, and so does the list of quick runs."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from ledger import BLOCKED, STAKE, VERDICTS, Ledger, slashed_round

from delora_api import settlement
from delora_api.db import ChainEvent, ChainWallet, Database, Job, migrate, utcnow
from delora_api.db.models import LiveNode, LiveRun
from delora_api.events import tailer
from delora_api.events.broadcaster import Broadcaster
from delora_api.lab import paths
from delora_api.lab.manager import LabManager
from delora_api.lab.models import LabJobRequest
from delora_api.live import wallets
from delora_api.settings import Settings

CLIENTS = list(VERDICTS)


@pytest.fixture
def db() -> Database:
    url = Settings().DATABASE_URL
    migrate.upgrade(url)
    return Database(url)


@pytest.fixture
def looked_at(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[], Any]], int]:
    """How many events a question goes through in Python."""
    n = 0
    about = settlement.about

    def counting(e: Any) -> str:
        nonlocal n
        n += 1
        return about(e)

    monkeypatch.setattr(settlement, "about", counting)

    def count(ask: Callable[[], Any]) -> int:
        nonlocal n
        n = 0
        ask()
        return n

    return count


def _quiet_round(ledger: Ledger, run: str, number: int) -> None:
    """A round of ten as nearly all are: everybody stakes, commits and reveals, nobody is slashed."""
    ledger.enrol(run, CLIENTS)
    ledger.round(run, "round-000", number, status="settled", phase="finalized", outcome="clean")
    ledger.commit(run, number, CLIENTS)
    ledger.reveal(run, number, CLIENTS)


def test_the_stake_of_a_run_costs_the_same_among_many_runs(
    db: Database, looked_at: Callable[[Callable[[], Any]], int]
) -> None:
    ledger = Ledger(db)
    slashed_round(ledger, "attacked", 1)
    _quiet_round(ledger, "quiet", 2)

    def costs() -> tuple[int, ...]:
        return (
            looked_at(lambda: settlement.run_stake(db, "quiet")),
            looked_at(lambda: settlement.run_stake(db, "attacked")),
            looked_at(lambda: settlement.slashes(db, "attacked")),
            looked_at(lambda: settlement.round_detail(db, "quiet", "round-000")),
        )

    alone = costs()
    assert alone[0] == 0, "a run without a slash has no stake event to go through"
    for i in range(3, 9):
        _quiet_round(ledger, f"other-{i}", i)
    assert costs() == alone


def test_a_run_gets_the_part_of_the_whole_list_that_is_its_own(db: Database) -> None:
    """The short way for one run and the long way for all say the same, also when one wallet takes
    part in several runs (ADR-025) and is rewarded or slashed between two rounds of another."""
    ledger, dice = Ledger(db), random.Random(7)
    runs = ["a", "b", "c", "quiet"]
    for run in runs:
        ledger.enrol(run, CLIENTS)
    with db.session() as s:  # one owner in "a" and "b", under two names
        s.add(
            ChainWallet(
                deployment_id=ledger.id,
                run_id="b",
                client_id="visitor",
                address=ledger.wallets["a", "client-00"],
            )
        )
    ledger.wallets["b", "visitor"] = ledger.wallets["a", "client-00"]
    for number in range(1, 25):
        run = dice.choice(runs)
        ledger.round(run, f"round-{number:03d}", number, status="settled", phase="finalized")
        ledger.commit(run, number, CLIENTS)
        if run == "quiet" or dice.random() < 0.3:
            continue
        there = [c for (r, c) in ledger.wallets if r == run]
        dice.shuffle(there)
        cut = dice.randint(1, 3)
        ledger.slash(run, number, there[:cut], there[cut : cut + dice.randint(1, 5)])
        if dice.random() < 0.5:
            ledger.event(
                "StakingVault",
                "StakeDeposited",
                node=ledger.wallets[run, there[0]],
                amount=str(STAKE),
                newBalance=str(STAKE),
            )
    whole = settlement.slashes(db, None)
    assert {i.run_id for i in whole.items} == {"a", "b", "c"}
    for run in [*runs, "unknown"]:
        own = settlement.slashes(db, run)
        assert own.items == [i for i in whole.items if i.run_id == run]
        for amount in ("confiscated", "burned", "redistributed"):
            total = sum(int(getattr(i, amount).split(".")[0]) for i in own.items)
            assert int(getattr(own, amount).split(".")[0]) == pytest.approx(
                total, abs=len(own.items)
            )


def test_what_became_of_a_stake_is_as_before(db: Database) -> None:
    ledger = Ledger(db)
    slashed_round(ledger, "attacked", 1)
    ledger.round("attacked", "round-001", 2)
    stake = settlement.run_stake(db, "attacked")
    assert stake is not None and stake.lost == dict.fromkeys(BLOCKED, "100")
    assert (stake.settled_rounds, stake.rounds, stake.confiscated) == (1, 2, "200")
    rows = {
        c.client_id: c for c in settlement.round_detail(db, "attacked", "round-000").client_rows
    }
    assert (rows["client-01"].stake_before, rows["client-01"].stake_after) == ("100", "0")
    assert rows["client-00"].stake_before == "100"
    assert rows["client-00"].stake_after == settlement.dlora(
        STAKE + int(_amount(db, ledger.wallets["attacked", "client-00"]))
    )


def _amount(db: Database, address: str) -> str:
    with db.session() as s:
        return next(
            str(e.args["amount"])
            for e in s.query(ChainEvent).filter(ChainEvent.name == "RewardCredited")
            if e.args["node"] == address
        )


def test_a_node_does_not_wait_for_the_history_of_the_others(
    db: Database, looked_at: Callable[[Callable[[], Any]], int]
) -> None:
    ledger = Ledger(db)
    ledger.enrol("live-x", CLIENTS)
    ledger.round("live-x", "round-000", 1)
    ledger.commit("live-x", 1, CLIENTS[:4])
    ledger.reveal("live-x", 1, CLIENTS[:2])
    with db.session() as s:
        s.add(
            LiveRun(
                id="x",
                name="x",
                model="distilbert",
                own_wallets=True,
                deployment_id=ledger.id,
                policy_file="default.yaml",
                rounds=3,
                min_nodes=4,
                status="open",
            )
        )
        s.flush()
        for c in CLIENTS:
            s.add(
                LiveNode(
                    run_id="x",
                    node_id=c,
                    key_sha256=c,
                    address=ledger.wallets["live-x", c],
                )
            )

    def look() -> wallets.ChainView:
        with db.session() as s:
            run = s.get(LiveRun, "x")
            assert run is not None
            found = wallets.view(s, run, "live-x", "round-000")
            assert found is not None
            return found

    alone = looked_at(look)
    for i in range(2, 8):
        _quiet_round(ledger, f"other-{i}", i)
    slashed_round(ledger, "attacked", 9)
    assert looked_at(look) == alone
    seen = look()
    assert set(seen.stakes.values()) == {STAKE} and len(seen.stakes) == len(CLIENTS)
    assert [seen.states.get(ledger.wallets["live-x", c]) for c in CLIENTS[:5]] == [
        "revealed",
        "revealed",
        "committed",
        "committed",
        None,
    ]
    assert not seen.slashed
    with db.session() as s:
        taken = ledger.wallets["attacked", BLOCKED[0]]
        assert wallets.was_slashed(s, ledger.id, taken)
        assert not wallets.was_slashed(s, ledger.id, ledger.wallets["live-x", CLIENTS[0]])


def test_a_finished_quick_run_is_put_together_once(
    db: Database, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(RUNS_DIR=tmp_path)
    manager = LabManager(settings, Broadcaster(), db=db)
    request = {
        "mode": "synthetic",
        "n_clients": 20,
        "attacker_ratio": 0.4,
        "dirichlet_alpha": 0.5,
        "attack": "backdoor",
        "rounds": 2,
        "seed": 1,
    }
    with db.session() as s:
        for i in range(6):
            s.add(Job(id=f"lab-{i}", kind="lab", status="succeeded", request=request))
        s.add(Job(id="lab-now", kind="lab", status="running", slot="lab", request=request))
        s.flush()
        now = s.get(Job, "lab-now")
        assert now is not None
        now.heartbeat_utc = utcnow()
    built = 0
    validate = LabJobRequest.model_validate

    def counting(*args: Any, **kw: Any) -> LabJobRequest:
        nonlocal built
        built += 1
        return validate(*args, **kw)

    monkeypatch.setattr(LabJobRequest, "model_validate", counting)
    first = manager.list_jobs()
    assert (built, len(first.items), first.running) == (7, 7, "lab-now")
    assert manager.list_jobs() == first
    assert built == 7, "nothing has changed"

    with db.session() as s:
        now = s.get(Job, "lab-now")
        assert now is not None
        now.progress, now.step = 0.5, "stage1"
    seen = {j.id: j for j in manager.list_jobs().items}
    assert (seen["lab-now"].progress, seen["lab-now"].step, built) == (0.5, "stage1", 8)

    log = paths.job_dir(settings, "lab-2") / "log.txt"
    log.parent.mkdir(parents=True)
    log.write_text("a late line\n")
    seen = {j.id: j for j in manager.list_jobs().items}
    assert seen["lab-2"].log_tail == ["a late line"], "a log may grow after the end of its job"
    assert manager.get("lab-2") == seen["lab-2"]

    with db.session() as s:
        gone = s.get(Job, "lab-3")
        assert gone is not None
        s.delete(gone)
    assert "lab-3" not in {j.id for j in manager.list_jobs().items}


def test_the_look_for_new_files_leaves_most_of_the_time_to_the_requests() -> None:
    """It costs more with every round. Then it comes less often; it never takes over the core."""
    looks: list[float] = []

    class Long:
        def scan(self) -> list[Any]:
            looks.append(time.monotonic())
            until = time.thread_time() + 0.05
            while time.thread_time() < until:
                pass
            return []

    async def some_time() -> None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(tailer.run(cast(Any, Long()), Broadcaster(), 0.01), 0.7)

    asyncio.run(some_time())
    pauses = [b - a for a, b in itertools.pairwise(looks)]
    assert pauses, "it looks again"
    assert min(pauses) >= 0.05 * (1 + tailer.REST) * 0.98
