"""P5-07: the read model of the chain (IF-API-25), on rows that are written straight into the
tables. That the bridge and the indexer write such rows is tested in delora-bridge."""

from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
import synth
from ledger import BLOCKED, CONTRACTS, ROLES, STAKE, VERDICTS, Ledger, file_hash, slashed_round

from delora_api import settlement
from delora_api.app import create_app
from delora_api.auth.roles import ROUTES, Role
from delora_api.db import utcnow
from delora_api.events.payloads import validate
from delora_api.settings import Settings

V1 = "/api/v1"


def _app(tmp: Path, **kw: Any) -> Any:
    """An API whose tables are there, as after its first start."""
    values: dict[str, Any] = {"RUNS_DIR": tmp / "runs", "INDEX_TTL_S": 0.0, **kw}
    app = create_app(Settings(**values))
    app.state.lab.ensure_ready()
    return app


@pytest.fixture
def app(tmp_path: Path) -> Any:
    return _app(tmp_path)


@pytest.fixture
def ledger(app: Any) -> Ledger:
    return Ledger(app.state.db)


@pytest.fixture
def api(app: Any) -> TestClient:
    return TestClient(app)


def _get(api: TestClient, path: str) -> dict[str, Any]:
    r = api.get(V1 + path)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


# ---------------------------------------------------------------- without a bridge


@pytest.mark.parametrize("tables", [False, True])
def test_before_any_bridge_the_answers_are_empty_and_not_an_error(
    tmp_path: Path, tables: bool
) -> None:
    """Also before the database has its tables: a server makes them with `db upgrade`."""
    c = TestClient(_app(tmp_path) if tables else create_app(Settings(RUNS_DIR=tmp_path / "runs")))
    status = _get(c, "/chain/status")
    assert status["mode"] == "not_deployed"
    assert status["bridge"] is None and status["rules"] is None
    page = _get(c, "/chain/rounds")
    assert page["items"] == [] and page["runs"] == [] and page["next_cursor"] is None
    assert (page["total"], page["settled"]) == (0, 0)
    assert _get(c, "/chain/slashes") == {
        "items": [],
        "confiscated": "0",
        "burned": "0",
        "redistributed": "0",
    }
    r = c.get(f"{V1}/chain/rounds/synth/round-000")
    assert r.status_code == 404 and r.json()["type"].endswith("chain-round-not-found")


# ---------------------------------------------------------------- status


def test_the_contracts_that_the_bridge_saw_need_no_settings(
    api: TestClient, ledger: Ledger
) -> None:
    ledger.bridge()
    status = _get(api, "/chain/status")
    assert (status["mode"], status["chain_id"]) == ("anvil", 31337)
    assert status["contracts"] == CONTRACTS and status["reporter"] == ROLES["reporter"]
    assert status["simulated"] is False
    assert status["rules"] == {
        "minimum_stake": "100",
        "max_participants": 64,
        "report_window_s": 3600,
        "dispute_window_s": 1800,
        "appeal_window_s": 7200,
        **ROLES,
    }
    bridge = status["bridge"]
    assert (bridge["state"], bridge["clock_offset_s"]) == ("running", 61.5)
    assert bridge["fast_forward"] is True and bridge["auto_attach"] == "off"
    # every other place that names the chain says the same
    assert _get(api, "/system")["chain"]["status"] == "anvil"
    assert _get(api, "/capabilities")["chain"]["mode"] == "anvil"


def test_a_bridge_that_says_nothing_any_more_is_stopped(api: TestClient, ledger: Ledger) -> None:
    ledger.bridge(age_s=settlement.BRIDGE_STALE_S + 5, state="chain_down", message="no answer")
    bridge = _get(api, "/chain/status")["bridge"]
    assert bridge["state"] == "stopped" and bridge["message"] is None


def test_a_running_bridge_says_what_it_waits_for(api: TestClient, ledger: Ledger) -> None:
    ledger.bridge(state="chain_down", message="http://127.0.0.1:8545 does not answer")
    bridge = _get(api, "/chain/status")["bridge"]
    assert bridge["state"] == "chain_down" and "does not answer" in bridge["message"]


def test_the_bridge_at_work_is_shown_not_the_one_before(api: TestClient, ledger: Ledger) -> None:
    ledger.bridge(id="old", slot=None, state="stopped", stopped_utc=utcnow())
    ledger.bridge(id="new", age_s=4)
    assert _get(api, "/chain/status")["bridge"]["state"] == "running"


@pytest.mark.parametrize("same", [True, False])
def test_configured_contracts_win_over_the_bridges(tmp_path: Path, same: bool) -> None:
    """The rules are those of the contracts the bridge saw: they are not shown beside others."""
    named = {k: v.upper().replace("0X", "0x") for k, v in CONTRACTS.items()}
    if not same:
        named["StakingVault"] = "0x" + "9" * 40
    app = _app(tmp_path, CHAIN_RPC_URL="http://node:8545", CHAIN_ID=31337, CHAIN_CONTRACTS=named)
    Ledger(app.state.db)
    status = _get(TestClient(app), "/chain/status")
    assert status["contracts"] == named
    assert (status["rules"] is not None) is same


def test_a_simulated_chain_shows_nothing_of_a_real_one(tmp_path: Path) -> None:
    app = _app(tmp_path, CHAIN_SIMULATED=True, CHAIN_ID=31337)
    ledger = Ledger(app.state.db)
    ledger.bridge()
    status = _get(TestClient(app), "/chain/status")
    assert status["simulated"] is True and status["contracts"] == {}
    assert status["bridge"] is None and status["rules"] is None


# ---------------------------------------------------------------- rounds


def test_a_row_counts_what_the_events_say(api: TestClient, ledger: Ledger) -> None:
    amounts = slashed_round(ledger)
    (row,) = _get(api, "/chain/rounds")["items"]
    assert (row["run_id"], row["round_id"], row["number"]) == ("synth", "round-000", 1)
    assert (row["status"], row["phase"], row["outcome"]) == ("settled", "finalized", "slashed")
    counts = {k: row[k] for k in ("clients", "committed", "revealed", "missing", "reported")}
    assert counts == {"clients": 10, "committed": 10, "revealed": 9, "missing": 1, "reported": 2}
    assert row["slashed"] == 2
    # what the division left over is burned as well, and no digit of it is lost
    assert row["burned"] == settlement.dlora(amounts["burned"])
    assert row["redistributed"] == settlement.dlora(amounts["redistributed"])
    assert amounts["burned"] > amounts["redistributed"]


def test_rounds_come_newest_first_in_pages(api: TestClient, ledger: Ledger) -> None:
    for n in range(5):
        ledger.round("run-a", f"round-{n:03d}", n + 1, status="settled" if n < 3 else "open")
    ledger.round("run-b", "round-000", None, status="queued", phase=None)
    first = _get(api, "/chain/rounds?limit=4")
    assert [(r["run_id"], r["round_id"]) for r in first["items"]] == [
        ("run-b", "round-000"),
        ("run-a", "round-004"),
        ("run-a", "round-003"),
        ("run-a", "round-002"),
    ]
    assert (first["total"], first["settled"], first["next_cursor"]) == (6, 3, 4)
    rest = _get(api, "/chain/rounds?limit=4&cursor=4")
    assert [r["number"] for r in rest["items"]] == [2, 1] and rest["next_cursor"] is None
    # a page counts all rounds, also those that are not on it
    assert (rest["total"], rest["settled"]) == (6, 3)
    only = _get(api, "/chain/rounds?run_id=run-b")
    assert only["total"] == 1 and only["items"][0]["number"] is None
    assert api.get(f"{V1}/chain/rounds?limit={settlement.MAX_LIMIT + 1}").status_code == 422
    assert api.get(f"{V1}/chain/rounds?cursor=-1").status_code == 422


def test_attached_runs_are_listed_and_detached_ones_are_not(
    api: TestClient, ledger: Ledger
) -> None:
    ledger.attach("run-a", first_round="round-002")
    ledger.attach("run-b", "auto", problem="the run's files are not in RUNS_DIR")
    ledger.attach("run-c", "off")
    runs = _get(api, "/chain/rounds")["runs"]
    assert [(r["run_id"], r["attached_by"]) for r in runs] == [("run-b", "auto"), ("run-a", "cli")]
    assert (
        runs[0]["problem"].startswith("the run's files") and runs[1]["first_round"] == "round-002"
    )
    assert [r["run_id"] for r in _get(api, "/chain/rounds?run_id=run-a")["runs"]] == ["run-a"]


def test_a_local_chain_that_began_again_is_another_one(app: Any, api: TestClient) -> None:
    """It has the same number and the same addresses; what was on the old one is gone."""
    old = Ledger(app.state.db, genesis="aa", seen=utcnow() - dt.timedelta(minutes=5))
    slashed_round(old)
    assert _get(api, "/chain/rounds")["total"] == 1
    new = Ledger(app.state.db, genesis="bb")
    assert _get(api, "/chain/rounds")["total"] == 0
    assert _get(api, "/chain/slashes")["items"] == []
    assert api.get(f"{V1}/chain/rounds/synth/round-000").status_code == 404
    new.round("synth", "round-000", 1)
    assert _get(api, "/chain/rounds/synth/round-000")["status"] == "open"


# ---------------------------------------------------------------- one round


def test_the_detail_follows_each_client_from_hash_to_stake(api: TestClient, ledger: Ledger) -> None:
    amounts = slashed_round(ledger)
    d = _get(api, "/chain/rounds/synth/round-000")
    rows = {c["client_id"]: c for c in d["client_rows"]}
    assert {c: r["verdict"] for c, r in rows.items()} == VERDICTS
    assert {c for c, r in rows.items() if r["state"] == "slashed"} == set(BLOCKED)
    each = amounts["redistributed"] // 7

    lost = rows["client-01"]
    assert (lost["reported"], lost["lost"], lost["gained"]) == (True, "100", None)
    assert (lost["stake_before"], lost["stake_after"]) == ("100", "0")

    kept = rows["client-00"]
    assert (kept["state"], kept["reported"], kept["lost"]) == ("revealed", False, None)
    assert kept["gained"] == settlement.dlora(each)
    assert (kept["stake_before"], kept["stake_after"]) == ("100", settlement.dlora(STAKE + each))
    # the file that was revealed is the one the firewall judged
    assert kept["revealed_sha256"] == kept["judged_sha256"] == file_hash("client-00")
    assert kept["artifact_uri"] == f"sha256:{file_hash('client-00')}"
    assert kept["address"] == ledger.wallets["synth", "client-00"]
    assert kept["commit_tx"] != kept["reveal_tx"]

    # a client that did not show its update shares in nothing and loses nothing
    silent = rows["client-07"]
    assert (silent["state"], silent["reveal_tx"], silent["gained"]) == ("missing", None, None)
    assert (silent["stake_before"], silent["stake_after"]) == ("100", "100")
    # Quarantined: out of the merge, and never reported
    assert rows["client-05"]["reported"] is False and rows["client-05"]["lost"] is None


def test_the_detail_brings_the_evidence_as_it_was_reported(api: TestClient, ledger: Ledger) -> None:
    slashed_round(ledger)
    d = _get(api, "/chain/rounds/synth/round-000")
    evidence = d["evidence"]
    assert evidence["reported_hash"] == evidence["table_hash"]
    assert [c["client_id"] for c in json.loads(evidence["table"])["clients"]] == list(VERDICTS)
    names = [e["name"] for e in d["events"]]
    assert names[0] == "CommitmentRecorded" and names[-1] == "SlashSettled"
    assert "StakeDeposited" not in names  # that is not of this round
    first = d["events"][0]
    assert (first["contract"], first["client_id"]) == ("RoundCoordinator", "client-00")
    assert first["at_utc"].endswith("Z") and first["args"]["roundId"] == "1"
    assert next(e for e in d["events"] if e["name"] == "SlashSettled")["client_id"] is None


def test_the_evidence_names_the_hash_that_was_sealed(api: TestClient, ledger: Ledger) -> None:
    """ADR-028: this hash stays on the chain, whatever the database says later."""
    ledger.enrol("synth", list(VERDICTS))
    table_hash = ledger.round("synth", "round-000", 1)
    assert _get(api, "/chain/rounds/synth/round-000")["evidence"]["sealed_hash"] is None
    ledger.event("RoundSeals", "RoundSealed", 1, tableHash=table_hash)
    evidence = _get(api, "/chain/rounds/synth/round-000")["evidence"]
    assert evidence["sealed_hash"] == evidence["table_hash"] == table_hash
    assert evidence["reported_hash"] is None  # nobody was reported, and it can be checked anyway


def test_an_open_round_promises_nothing_about_the_stake(api: TestClient, ledger: Ledger) -> None:
    everybody = list(VERDICTS)
    ledger.enrol("synth", everybody)
    ledger.round("synth", "round-000", 1)
    ledger.commit("synth", 1, everybody[:3])
    rows = _get(api, "/chain/rounds/synth/round-000")["client_rows"]
    assert [r["state"] for r in rows[:4]] == ["committed"] * 3 + ["waiting"]
    assert all(r["stake_before"] == "100" and r["stake_after"] is None for r in rows)


def test_who_did_not_commit_in_time_took_no_part(api: TestClient, ledger: Ledger) -> None:
    ledger.enrol("synth", list(VERDICTS))
    ledger.round("synth", "round-000", 1, phase="reveal")
    ledger.commit("synth", 1, ["client-00"])
    rows = _get(api, "/chain/rounds/synth/round-000")["client_rows"]
    assert [r["state"] for r in rows[:2]] == ["committed", "absent"]


def test_an_appeal_is_the_clients_own(api: TestClient, ledger: Ledger) -> None:
    ledger.enrol("synth", list(VERDICTS))
    table_hash = ledger.round("synth", "round-000", 1, phase="verifying", report_status="appealed")
    ledger.report("synth", 1, BLOCKED, table_hash)
    ledger.event(
        "SlashingEngine",
        "AnomalyReportAppealed",
        1,
        appellant=ledger.wallets["synth", "client-04"],
        appealDeadline="1798117200",
        reason="unusual data",
    )
    rows = {c["client_id"]: c for c in _get(api, "/chain/rounds/synth/round-000")["client_rows"]}
    assert [c for c, r in rows.items() if r["reported"]] == BLOCKED
    assert [c for c, r in rows.items() if r["appealed"]] == ["client-04"]


def test_the_steps_say_what_was_sent_and_what_failed(api: TestClient, ledger: Ledger) -> None:
    ledger.round("synth", "round-000", 1, status="failed", error="deposit of client-02: no gas")
    ledger.step("synth", "", "deposit", "client-02", status="failed", tx_hash=None, error="no gas")
    ledger.step("synth", "", "deposit", "client-03")  # done: not a matter of this round
    ledger.step("synth", "round-000", "start_round", sent_utc=utcnow())
    ledger.step("synth", "round-001", "start_round")
    d = _get(api, "/chain/rounds/synth/round-000")
    assert [(s["step"], s["client_id"], s["status"]) for s in d["steps"]] == [
        ("deposit", "client-02", "failed"),
        ("start_round", None, "confirmed"),
    ]
    assert d["steps"][0]["error"] == "no gas" and d["steps"][0]["sent_utc"] is None
    assert d["steps"][1]["gas_used"] == 21_000
    assert d["error"] == "deposit of client-02: no gas"
    # a round that is over was not held up by it
    ledger.round("synth", "round-002", 2, status="settled", outcome="clean")
    ledger.step("synth", "round-002", "reveal", "client-01", status="failed", error="too late")
    over = _get(api, "/chain/rounds/synth/round-002")
    assert [(s["step"], s["error"]) for s in over["steps"]] == [("reveal", "too late")]


# ---------------------------------------------------------------- slashes


def test_a_slash_says_who_lost_and_who_gained(api: TestClient, ledger: Ledger) -> None:
    amounts = slashed_round(ledger)
    body = _get(api, "/chain/slashes")
    (slash,) = body["items"]
    assert (slash["run_id"], slash["round_id"], slash["number"]) == ("synth", "round-000", 1)
    assert [(a["client_id"], a["before"], a["after"]) for a in slash["attackers"]] == [
        (c, "100", "0") for c in BLOCKED
    ]
    assert len(slash["honest"]) == 7
    assert all(
        a["after"] == settlement.dlora(STAKE + amounts["redistributed"] // 7)
        for a in slash["honest"]
    )
    # nothing appears and nothing is lost: the three amounts add up to the wei
    assert body["confiscated"] == "200"
    assert amounts["burned"] + amounts["redistributed"] == amounts["confiscated"]
    assert (body["burned"], slash["burned"]) == (settlement.dlora(amounts["burned"]),) * 2
    assert _get(api, "/chain/slashes?run_id=another")["items"] == []


def test_the_second_slash_starts_from_the_stakes_after_the_first(
    api: TestClient, ledger: Ledger
) -> None:
    first = slashed_round(ledger)
    ledger.round("synth", "round-001", 2, status="settled", phase="finalized", outcome="slashed")
    ledger.slash("synth", 2, ["client-05"], ["client-00", "client-02"])
    newest, oldest = _get(api, "/chain/slashes")["items"]
    assert (newest["number"], oldest["number"]) == (2, 1)
    after_first = settlement.dlora(STAKE + first["redistributed"] // 7)
    assert newest["attackers"][0]["before"] == after_first
    assert [a["before"] for a in newest["honest"]] == [after_first] * 2


def test_a_slash_of_a_round_that_was_not_opened_here_names_no_run(
    api: TestClient, ledger: Ledger
) -> None:
    ledger.enrol("elsewhere", ["client-00", "client-01"])
    ledger.slash("elsewhere", 9, ["client-01"], ["client-00"])
    (slash,) = _get(api, "/chain/slashes")["items"]
    assert (slash["run_id"], slash["round_id"], slash["number"]) == (None, None, 9)


@pytest.mark.parametrize(
    ("wei", "text"),
    [
        (0, "0"),
        (STAKE, "100"),
        (STAKE // 2, "50"),
        (1, "0.000000000000000001"),
        (133_333_333_333_333_333_333, "133.333333333333333333"),
        ("10" + "0" * 30, "10" + "0" * 12),
    ],
)
def test_amounts_are_exact(wei: int | str, text: str) -> None:
    assert settlement.dlora(wei) == text


# ---------------------------------------------------------------- where else it shows


def test_the_attack_monitor_gets_the_stake_of_its_run(tmp_path: Path) -> None:
    synth.build(tmp_path / "runs")
    app = _app(tmp_path)
    api = TestClient(app)
    assert _get(api, "/runs/synth/attacks")["stake"] is None
    ledger = Ledger(app.state.db)
    assert _get(api, "/runs/synth/attacks")["stake"] is None  # contracts, and nothing on them
    amounts = slashed_round(ledger)
    ledger.round("synth", "round-001", 2)
    stake = _get(api, "/runs/synth/attacks")["stake"]
    assert (stake["settled_rounds"], stake["rounds"]) == (1, 2)
    assert stake["lost"] == dict.fromkeys(BLOCKED, "100")
    assert stake["confiscated"] == "200"
    assert stake["burned"] == settlement.dlora(amounts["burned"])
    assert _get(api, "/runs/field/attacks")["stake"] is None


def test_what_the_bridge_writes_reaches_the_websocket(tmp_path: Path) -> None:
    app = _app(tmp_path, JOB_EVENTS_POLL_S=0.02, EVENTS_POLL_S=0.02)
    ledger = Ledger(app.state.db)
    ledger.tell("chain.status.changed", None, None, {"mode": "anvil", "chain_id": 31337})  # old
    moved = {"run_id": "synth", "round_id": "round-000", "phase": "reveal"}
    slash = {
        "run_id": "synth",
        "round_id": "round-000",
        "attackers": 2,
        "burned": "100",
        "redistributed": "100",
    }
    with TestClient(app) as c, c.websocket_connect(f"{V1}/ws/events") as ws:
        time.sleep(0.3)  # the relay notes first what is there already, and does not tell it
        ledger.tell("chain.round.updated", "synth", "round-000", moved)
        first = json.loads(ws.receive_text())
        ledger.tell("not.for.the.public", "synth", "round-000", {"secret": 1})
        ledger.tell("chain.slash.executed", "synth", "round-000", slash)
        second = json.loads(ws.receive_text())
    assert (first["type"], first["payload"]) == ("chain.round.updated", moved)
    assert (first["experiment"], first["round"]) == ("synth", "round-000")
    assert (second["type"], second["payload"]) == ("chain.slash.executed", slash)
    for event in (first, second):
        validate(event)


def _metric(text: str, name: str) -> float | None:
    values = [line.split()[-1] for line in text.splitlines() if line.startswith(name + " ")]
    return float(values[0]) if values else None


def _stuck(text: str) -> dict[str, float | None]:
    return {
        w: _metric(text, f'delora_bridge_stuck{{what="{w}"}}') for w in ("step", "round", "run")
    }


def test_metrics_miss_no_bridge_where_there_is_no_chain(app: Any, api: TestClient) -> None:
    text = api.get("/metrics").text
    assert "delora_bridge" not in text and "delora_chain_rounds" not in text
    ledger = Ledger(app.state.db)
    assert _metric(api.get("/metrics").text, "delora_bridge_up") == 0  # contracts, no bridge
    ledger.bridge(state="chain_down", message="no answer")
    slashed_round(ledger)
    ledger.round("synth", "round-001", 2, status="failed", error="x")
    ledger.step("synth", "round-001", "report", status="failed")
    ledger.attach("other", problem="its files are gone")
    text = api.get("/metrics").text
    assert _metric(text, "delora_bridge_up") == 1
    assert _metric(text, "delora_bridge_chain_up") == 0
    assert _stuck(text) == {"step": 1, "round": 1, "run": 1}
    for status, n in (("settled", 1), ("failed", 1), ("open", 0), ("queued", 0)):
        assert _metric(text, f'delora_chain_rounds{{status="{status}"}}') == n


def test_nobody_is_called_for_what_is_over(app: Any, api: TestClient) -> None:
    """A step that a finished round ended without, and a run that a person took off the list."""
    ledger = Ledger(app.state.db)
    ledger.attach("synth")
    slashed_round(ledger)
    ledger.step("synth", "round-000", "reveal", "client-07", status="failed", error="too late")
    ledger.attach("gone", "off", problem="its files are gone")
    ledger.round("gone", "round-000", None, status="failed", error="70 clients")
    ledger.step("gone", "", "deposit", "client-00", status="failed", error="no gas")
    text = api.get("/metrics").text
    assert _stuck(text) == {"step": 0, "round": 0, "run": 0}
    assert _metric(text, 'delora_chain_rounds{status="failed"}') == 0
    assert _metric(text, 'delora_chain_rounds{status="settled"}') == 1


def test_everybody_who_may_look_may_look_at_the_chain() -> None:
    """Reading needs the lowest role, like the verdicts. Nothing of the chain can be changed here:
    the bridge's commands are a program on the server, and no route."""
    reads = {"getChainStatus", "listChainRounds", "getChainRound", "listChainSlashes"}
    assert {name for name in ROUTES if "hain" in name} == reads
    assert all(ROUTES[name] == Role.viewer for name in reads)
