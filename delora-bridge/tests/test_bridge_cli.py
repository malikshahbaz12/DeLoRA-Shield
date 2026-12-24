"""P5-06: the commands. Those that change something on the chain are in test_bridge_anvil.py; here
are the ones that only look, and what every command says when it cannot work."""

from __future__ import annotations

import datetime as dt
import json
import os
import signal
import socket
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from delora_api.db import Database, migrate, utcnow
from delora_api.db.models import ChainBridge
from delora_api.settings import Settings
from delora_bridge.bridge import STALE_S
from delora_bridge.cli import main, parser
from delora_bridge.records import Records, StepKey
from delora_bridge.settings import BridgeSettings
from delora_bridge.verdicts import RoundFacts

PASSPHRASE = "correct horse battery staple"


def _said(capsys: pytest.CaptureFixture[str]) -> tuple[str, str]:
    got = capsys.readouterr()
    return got.out, got.err


def _bridge_row(db: Database, **values: object) -> None:
    row = {
        "id": "one",
        "slot": "main",
        "hostname": socket.gethostname(),
        "pid": 1,
        "state": "running",
        "settings": BridgeSettings().public(),
        "heartbeat_utc": utcnow(),
        **values,
    }
    with db.session() as s:
        s.add(ChainBridge(**row))


# ---------------------------------------------------------------- status, check


def test_status_before_any_bridge(db: Database, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["status"]) == 0
    out, _ = _said(capsys)
    assert "No bridge has run" in out and "delora-bridge run" in out
    assert main(["status", "--json"]) == 0
    assert json.loads(_said(capsys)[0]) == {
        "bridge": None,
        "deployment": None,
        "runs": [],
        "open_steps": [],
    }


def test_status_does_not_make_tables(api: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["status"]) == 1
    assert "db upgrade" in _said(capsys)[1]
    assert migrate.current_revision(api.DATABASE_URL) is None


def test_status_says_what_is_stuck_and_what_to_do(
    db: Database, records: Records, capsys: pytest.CaptureFixture[str]
) -> None:
    _bridge_row(db, block_number=7)
    records.attach("lab--one", "cli")
    row = records.queue(RoundFacts("lab--one", "round-000", Path("x"), "cd" * 32, (), "{}"))
    records.update_round(row.id, chain_round_id=3, status="failed", error="report: no gas")
    step = records.step(StepKey("lab--one", "round-000", "report"))
    records.update_step(step, status="failed", attempts=5, error="insufficient funds for gas")

    assert main(["status"]) == 0
    out, _ = _said(capsys)
    for text in ("lab--one (attached: cli)", "#3", "failed", "report: no gas", "block 7"):
        assert text in out
    assert f"Step {step.id}" in out and "delora-bridge retry --run RUN" in out

    assert main(["status", "--json"]) == 0
    found = json.loads(_said(capsys)[0])
    assert found["runs"][0]["rounds"][0]["error"] == "report: no gas"
    assert [(s["step"], s["status"], s["attempts"]) for s in found["open_steps"]] == [
        ("report", "failed", 5)
    ]


def test_a_step_of_a_round_that_is_over_is_nobodys_task(
    db: Database, records: Records, capsys: pytest.CaptureFixture[str]
) -> None:
    records.attach("lab--one", "cli")
    row = records.queue(RoundFacts("lab--one", "round-000", Path("x"), "cd" * 32, (), "{}"))
    for name in ("round-000", "round-001"):
        step = records.step(StepKey("lab--one", name, "reveal", "client-03"))
        records.update_step(step, status="failed", error=f"too late in {name}")
    assert [s.round_id for s in records.open_steps()] == ["round-000", "round-001"]
    records.update_round(row.id, status="settled", outcome="clean")
    assert [s.round_id for s in records.open_steps()] == ["round-001"]
    assert main(["status"]) == 0
    out, _ = _said(capsys)
    assert "too late in round-001" in out and "too late in round-000" not in out
    assert records.retry("lab--one") == 1
    records.detach("lab--one")
    assert records.open_steps() == []


def test_check_is_the_containers_health(db: Database) -> None:
    assert main(["check"]) == 1  # no bridge has run here
    _bridge_row(db, pid=os.getppid())  # a program that is running
    assert main(["check"]) == 0
    with db.session() as s:
        row = s.get(ChainBridge, "one")
        assert row is not None
        row.heartbeat_utc = utcnow() - dt.timedelta(seconds=STALE_S + 1)
    assert main(["check"]) == 1


# ---------------------------------------------------------------- when it cannot work


def test_a_wrong_setting_ends_with_2_and_shows_no_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DELORA_BRIDGE_CHAIN_ID", "1")
    monkeypatch.setenv("DELORA_BRIDGE_PASSPHRASE", PASSPHRASE)
    for command in (["run"], ["status"], ["resolve-appeal", "--round", "1", "--uphold"]):
        assert main(command) == 2
        err = _said(capsys)[1]
        assert "DELORA_BRIDGE_CHAIN_ID is 1; it must be 31337 (Anvil)" in err
        assert PASSPHRASE not in err


def test_a_silent_node_is_named_without_its_key(
    run: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DELORA_BRIDGE_RPC_URL", "http://127.0.0.1:9/v2/a-providers-key")
    assert main(["dry-run", "--run", run]) == 1
    err = _said(capsys)[1]
    assert "http://127.0.0.1:9 does not answer" in err and "providers-key" not in err


def test_an_unknown_run_is_named(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["dry-run", "--run", "lab--nothing"]) == 1
    assert "there is no run lab--nothing" in _said(capsys)[1]


@pytest.fixture
def _signals_kept() -> Iterator[None]:
    """`run` takes the stop signals for itself; the test program wants them back."""
    mine = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM)}
    yield
    for number, handler in mine.items():
        signal.signal(number, handler)


@pytest.mark.usefixtures("_signals_kept")
def test_public_chains_get_no_public_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DELORA_BRIDGE_CHAIN_ID", "421614")
    assert main(["resolve-appeal", "--round", "1", "--reject"]) == 2
    assert "DELORA_BRIDGE_ARBITER_KEYSTORE" in _said(capsys)[1]
    assert main(["run"]) == 2
    assert "needs keys of your own" in _said(capsys)[1]


def test_an_appeal_is_decided_one_way_or_the_other(capsys: pytest.CaptureFixture[str]) -> None:
    for wrong in ([], ["--uphold", "--reject"]):
        with pytest.raises(SystemExit) as refused:
            parser().parse_args(["resolve-appeal", "--round", "1", *wrong])
        assert refused.value.code == 2
    capsys.readouterr()


# ---------------------------------------------------------------- keys, rehearsal


def test_keys_makes_files_and_shows_addresses_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = tmp_path / "passphrase"
    secret.write_text(PASSPHRASE + "\n")
    monkeypatch.setenv("DELORA_BRIDGE_PASSPHRASE_FILE", str(secret))
    folder = tmp_path / "keys"
    assert main(["keys", "--folder", str(folder)]) == 0
    out, err = _said(capsys)
    lines = [line for line in out.splitlines() if line.startswith("DELORA_BRIDGE_")]
    assert [line.split("=")[0] for line in lines] == [
        "DELORA_BRIDGE_OPERATOR_KEYSTORE",
        "DELORA_BRIDGE_REPORTER_KEYSTORE",
        "DELORA_BRIDGE_SEED_KEYSTORE",
    ]
    assert out.count("0x") == 2 and PASSPHRASE not in out + err
    files = sorted(folder.iterdir())
    assert [f.name for f in files] == ["clients-seed.json", "operator.json", "reporter.json"]
    assert all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in files)

    assert main(["keys", "--folder", str(folder)]) == 2
    assert "exists already; nothing was changed" in _said(capsys)[1]

    # one key is changed: only its file is made
    assert main(["keys", "--folder", str(tmp_path / "new"), "--only", "reporter"]) == 0
    assert [f.name for f in (tmp_path / "new").iterdir()] == ["reporter.json"]


def test_a_rehearsal_says_that_its_updates_are_generated(
    api: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rehearse", "--no-attach", "--rounds", "2"]) == 0
    out, _ = _said(capsys)
    assert "2 rounds of generated updates, judged by the firewall" in out
    (folder,) = (api.runs_root() / "lab").iterdir()
    for file in folder.glob("round-*/manifest.json"):
        manifest = json.loads(file.read_text())
        assert manifest["simulated"] is True and manifest["mode"] == "synthetic"


def test_a_ring_needs_four(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rehearse", "--no-attach", "--attackers", "3"]) == 1
    assert "4 attackers or more" in _said(capsys)[1]
