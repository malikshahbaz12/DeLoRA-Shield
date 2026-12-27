"""P5-05: one bridge works at a time, with the keys the contracts know, on the runs it was given.
What it does with a round is tested on a real chain in test_bridge_anvil.py."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from fake_chain import DEPLOYMENT, KEYS
from sqlalchemy import inspect, select

from delora_api.db import Database, migrate, utcnow
from delora_api.db.models import BridgeEvent, ChainBridge, ChainStep
from delora_api.settings import Settings
from delora_bridge import bridge as bridge_module
from delora_bridge import rehearsal
from delora_bridge.bridge import (
    SLOT,
    STALE_S,
    Bridge,
    alive,
    check_roles,
    database_ready,
    running_bridge,
    signer_of,
)
from delora_bridge.keys import Keyring
from delora_bridge.records import Records
from delora_bridge.settings import BridgeSettings, ConfigError
from delora_bridge.state_machine import Standing
from delora_common.policy import load_policy


def _until(true: Callable[[], bool], seconds: float = 20.0) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return
        time.sleep(0.02)
    raise AssertionError("it did not happen in time")


@pytest.fixture
def other_process() -> Iterator[subprocess.Popen[bytes]]:
    """A program that is running, and is not this one."""
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    yield process
    process.kill()
    process.wait()


def _hold(db: Database, *, pid: int, host: str | None = None, age_s: float = 0.0) -> None:
    """Another bridge has the slot."""
    with db.session() as s:
        s.add(
            ChainBridge(
                id="another",
                slot=SLOT,
                hostname=host or socket.gethostname(),
                pid=pid,
                state="running",
                settings=BridgeSettings().public(),
                heartbeat_utc=utcnow() - dt.timedelta(seconds=age_s),
            )
        )


def _line(db: Database, id_: str) -> ChainBridge:
    with db.session() as s:
        row = s.get(ChainBridge, id_)
    assert row is not None
    return row


# ---------------------------------------------------------------- the database


def test_the_tables_are_made_on_one_computer_and_asked_for_on_a_server(api: Settings) -> None:
    server = api.model_copy(update={"MODE": "server"})
    with pytest.raises(ConfigError, match="db upgrade"):
        database_ready(server, Database(api.DATABASE_URL))
    assert migrate.current_revision(api.DATABASE_URL) is None
    database_ready(api, Database(api.DATABASE_URL))
    assert migrate.is_current(api.DATABASE_URL)
    database_ready(server, Database(api.DATABASE_URL))


def test_the_chain_tables_come_and_go_with_their_migration(api: Settings) -> None:
    def tables() -> set[str]:
        engine = Database(api.DATABASE_URL).engine
        names = set(inspect(engine).get_table_names())
        engine.dispose()
        return {n for n in names if n.startswith("chain_") or n == "bridge_events"}

    migrate.upgrade(api.DATABASE_URL, "0004")
    assert tables() == set()
    migrate.upgrade(api.DATABASE_URL, "0005")
    assert len(tables()) == 9
    migrate.downgrade(api.DATABASE_URL, "0004")
    assert tables() == set()


# ---------------------------------------------------------------- one at a time


def test_a_second_bridge_waits_until_the_first_is_gone(
    db: Database, api: Settings, other_process: subprocess.Popen[bytes]
) -> None:
    _hold(db, pid=other_process.pid)
    second = Bridge(BridgeSettings(), api)
    got: list[bool] = []
    waiting = threading.Thread(target=lambda: got.append(second._claim()))
    waiting.start()
    time.sleep(1.5)
    assert waiting.is_alive() and got == []
    other_process.kill()
    other_process.wait()
    waiting.join(timeout=20)
    assert got == [True] and _line(db, second.id).slot == SLOT
    gone = _line(db, "another")
    assert (gone.slot, gone.state) == (None, "stopped") and gone.stopped_utc is not None


def test_a_waiting_bridge_can_be_stopped(
    db: Database, api: Settings, other_process: subprocess.Popen[bytes]
) -> None:
    _hold(db, pid=other_process.pid)
    second = Bridge(BridgeSettings(), api)
    second.stop.set()
    assert second._claim() is False
    assert running_bridge(db) is not None


def test_a_bridge_on_another_computer_is_gone_when_its_heartbeat_stops(db: Database) -> None:
    _hold(db, pid=1, host="another-computer", age_s=STALE_S - 10)
    assert running_bridge(db) is not None
    with db.session() as s:
        row = s.get(ChainBridge, "another")
        assert row is not None
        row.heartbeat_utc = utcnow() - dt.timedelta(seconds=STALE_S + 1)
    assert running_bridge(db) is None


def test_a_restarted_container_takes_its_own_place(db: Database) -> None:
    """It has the same name and the same process number as before."""
    _hold(db, pid=os.getpid())
    assert not alive(_line(db, "another"))


def test_a_bridge_that_lost_its_place_stops(
    db: Database, api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sleeping laptop wakes up, and another bridge has taken over in the meantime."""
    monkeypatch.setattr(bridge_module, "HEARTBEAT_S", 0.05)
    mine = Bridge(BridgeSettings(), api)
    assert mine._claim()
    beat = threading.Thread(target=mine._beat, daemon=True)
    beat.start()
    with db.session() as s:
        row = s.get(ChainBridge, mine.id)
        assert row is not None
        row.slot = None
    _until(mine.stop.is_set)
    beat.join(timeout=5)
    assert mine._lost_slot


def test_a_stop_signal_ends_the_heartbeat_and_says_goodbye(db: Database, api: Settings) -> None:
    mine = Bridge(BridgeSettings(), api)
    assert mine._claim()
    beat = threading.Thread(target=mine._beat, daemon=True)
    beat.start()
    mine.request_stop()
    _until(mine.stop.is_set)
    mine._release()
    beat.join(timeout=5)
    row = _line(db, mine.id)
    assert (row.slot, row.state) == (None, "stopped") and not mine._lost_slot
    with db.session() as s:
        told = [e.payload for e in s.scalars(select(BridgeEvent)) if "status" in e.type]
    assert told == [{"mode": "anvil", "chain_id": 31337}] * 2  # it came and it went


# ---------------------------------------------------------------- keys and contracts


def test_the_contracts_must_know_the_keys() -> None:
    ours = dataclasses.replace(
        DEPLOYMENT,
        roles={"operator": KEYS.operator.address, "reporter": KEYS.reporter.address},
    )
    check_roles(ours, KEYS)
    with pytest.raises(ConfigError, match="contracts' operator is"):
        check_roles(DEPLOYMENT, KEYS)


def test_a_step_is_sent_again_with_the_key_that_signed_it() -> None:
    def signer(step: str, client: str = "") -> str:
        account = signer_of(ChainStep(run_id="r", step=step, client_id=client), KEYS)
        assert account is not None
        return account.address

    assert signer("start_round") == KEYS.operator.address
    assert signer("send_gas", "client-00") == KEYS.operator.address  # paid to it, not by it
    assert signer("report") == KEYS.reporter.address
    assert signer("commit", "client-00") == KEYS.client("r", "client-00").address


# ---------------------------------------------------------------- which runs


@pytest.fixture
def attaching(api: Settings, records: Records) -> Callable[..., Bridge]:
    """A bridge that knows the contracts and looks for new runs."""

    def make(auto: str, first_seen_ago_s: float = 60.0) -> Bridge:
        bridge = Bridge(BridgeSettings(AUTO_ATTACH=auto), api)  # type: ignore[arg-type]
        bridge.records = records
        bridge.first_seen = utcnow() - dt.timedelta(seconds=first_seen_ago_s)
        return bridge

    return make


def _make_run(api: Settings, name: str, **changes: Any) -> str:
    run = rehearsal.make_run(api.runs_root(), load_policy(rehearsal.POLICY), name=name, rounds=2)
    file = api.runs_root() / "lab" / name / "round-000" / "manifest.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), **changes}))
    return run


def _attached(records: Records) -> dict[str, tuple[str, str | None]]:
    return {a.run_id: (a.source, a.first_round) for a in records.attachments()}


def test_no_run_is_taken_unless_somebody_says_so(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    _make_run(api, "one")
    attaching("off")._attach_new_runs()
    assert _attached(records) == {}


def test_live_runs_can_be_taken_by_themselves(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    _make_run(api, "generated")
    live = _make_run(api, "with-nodes", live=True)
    attaching("live")._attach_new_runs()
    assert _attached(records) == {live: ("auto", "round-000")}


def test_only_rounds_that_finish_from_now_on_are_taken(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    """Old results are never put on a chain by themselves."""
    old, both = _make_run(api, "old"), _make_run(api, "both")
    past = time.time() - 3600
    for name, rounds in (("old", (0, 1)), ("both", (0,))):
        for r in rounds:
            file: Path = api.runs_root() / "lab" / name / f"round-00{r}" / "round_result.json"
            os.utime(file, (past, past))
    attaching("new")._attach_new_runs()
    assert old not in _attached(records) and _attached(records)[both] == ("auto", "round-001")


def test_an_imported_run_is_an_old_result_although_its_files_are_new(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    """import-run writes the files today; the verdicts were made on the other computer before."""
    imported = _make_run(api, "imported")
    for r in (0, 1):
        file: Path = api.runs_root() / "lab" / "imported" / f"round-00{r}" / "round_result.json"
        made = (utcnow() - dt.timedelta(days=3)).isoformat(timespec="seconds")
        file.write_text(json.dumps({**json.loads(file.read_text()), "created_utc": made}))
    attaching("new")._attach_new_runs()
    assert imported not in _attached(records)


def test_a_run_that_was_detached_by_hand_stays_out(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    run = _make_run(api, "one")
    bridge = attaching("new")
    bridge._attach_new_runs()
    assert records.detach(run) and _attached(records) == {}
    bridge._attach_new_runs()
    assert _attached(records) == {}
    assert records.attach(run, "cli") and _attached(records) == {run: ("cli", None)}


def test_a_run_keeps_the_wallets_it_began_with(
    api: Settings, records: Records, attaching: Callable[..., Bridge]
) -> None:
    """Another seed makes other wallets, which could not reveal what is committed. The run waits and
    says why, and it goes on by itself once the right file is back."""
    _make_run(api, "one")
    bridge = attaching("new")
    bridge._attach_new_runs()

    def problem_with(keys: Keyring) -> str | None:
        bridge.keys = keys
        bridge.settler = Mock(settle=Mock(return_value=Standing("waiting")))
        bridge._settle_run(records.attachments()[0])
        return records.attachments()[0].problem

    assert problem_with(KEYS) is None
    other = problem_with(Keyring(KEYS.operator, KEYS.reporter, b"\x02" * 32))
    assert other is not None and "client-00 and 9 more had another wallet before" in other
    assert problem_with(KEYS) is None
