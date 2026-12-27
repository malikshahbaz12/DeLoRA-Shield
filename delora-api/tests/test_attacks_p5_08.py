"""P5-08: the attack read model (IF-API-21) joins verdicts, attribution and ground truth on the API
side. The Studio case is part of test_studio_i29.py::test_scripted_session_end_to_end."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
import synth

from delora_api import service
from delora_api.app import create_app
from delora_api.attacks import StudioRoundTruth, StudioTruth, run_attacks
from delora_api.auth.roles import ROUTES, Role
from delora_api.index import RunIndex
from delora_api.schemas import RunStake
from delora_api.settings import Settings

V1 = "/api/v1"


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return synth.build(tmp_path_factory.mktemp("attacks") / "runs")


@pytest.fixture
def runs(built: Path, tmp_path: Path) -> Path:
    out = tmp_path / "runs"
    shutil.copytree(built, out)
    return out


def _client(runs: Path) -> TestClient:
    return TestClient(create_app(Settings(RUNS_DIR=runs, INDEX_TTL_S=0.0)))


def _get(runs: Path, run: str = "synth") -> dict[str, Any]:
    r = _client(runs).get(f"{V1}/runs/{run}/attacks")
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def _attribute(runs: Path, client: str, payload: str) -> dict[str, Any]:
    """Write an attribution record for one client into every round of the audit log."""
    record = {
        "schema": 1,
        "payload": payload,
        "coordination": {"kind": "lone", "ring_id": None, "ring_size": 1},
        "first_flagged_round": "round-000",
        "layers": [],
        "confidence": 0.5,
        "features": {},
    }
    audit = runs / "synth" / "audit.jsonl"
    recs = [json.loads(x) for x in audit.read_text().splitlines()]
    for rec in recs:
        if rec["client_id"] == client:
            rec["extra"]["attribution"] = record
    audit.write_text("\n".join(json.dumps(x) for x in recs) + "\n")
    return record


def test_rounds_equal_the_client_list_and_the_evaluation(runs: Path) -> None:
    c = _client(runs)
    body = c.get(f"{V1}/runs/synth/attacks").json()
    assert body["truth"] == "simulator_labels"
    assert [a["name"] for a in body["attacks"]] == ["backdoor"]
    assert [r["round_id"] for r in body["rounds"]] == ["round-000", "round-001", "round-002"]
    for r in body["rounds"]:
        base = f"{V1}/experiments/synth/rounds/{r['round_id']}"
        listed = c.get(f"{base}/clients").json()["items"]
        ev = c.get(f"{base}/evaluation").json()
        assert [(x["client_id"], x["verdict"]) for x in r["clients"]] == [
            (x["client_id"], x["verdict"]) for x in listed
        ]
        assert {x["client_id"] for x in r["clients"] if x["actual"] != "honest"} == synth.ATTACKERS
        assert r["attackers"] == len(synth.ATTACKERS)
        assert (r["recall"], r["honest_fpr"]) == (ev["recall"], ev["honest_fpr"])
        assert r["cta"] is None and r["asr"] is None  # this run measured neither
    caught = [
        r["round_id"]
        for r in body["rounds"]
        if any(x["attacking"] and x["verdict"] in ("QUARANTINE", "BLOCK") for x in r["clients"])
    ]
    assert body["first_detection_round"] == caught[0]


@pytest.mark.parametrize(
    ("client", "payload", "outcome"),
    [
        ("client-01", "backdoor_like", "correct"),
        ("client-01", "noise_like", "incorrect"),
        ("client-01", "unknown", "not_identified"),
        ("client-02", "backdoor_like", "false_alarm"),
    ],
)
def test_suspected_against_actual_attack(
    runs: Path, client: str, payload: str, outcome: str
) -> None:
    record = _attribute(runs, client, payload)
    cells = {x["client_id"]: x for x in _get(runs)["rounds"][0]["clients"]}
    cell = cells.pop(client)
    assert cell["attribution_outcome"] == outcome
    # the fields are the audit log's own
    shown = cell["attribution"]
    assert shown["payload"] == record["payload"]
    assert shown["coordination"] == record["coordination"]["kind"]
    assert shown["ring_id"] == record["coordination"]["ring_id"]
    assert shown["confidence"] == record["confidence"]
    assert shown["first_flagged_round"] == record["first_flagged_round"]
    assert all(x["attribution_outcome"] is None for x in cells.values())


def test_no_ground_truth_for_a_run_that_is_not_simulated(runs: Path) -> None:
    labels = runs / "field" / "_labels"
    labels.mkdir()
    (labels / "round-000.json").write_text(
        json.dumps({"round_id": "round-000", "labels": {"client-01": "backdoor"}})
    )
    body = _get(runs, "field")
    assert body["truth"] == "none" and body["attacks"] == [] and body["definition"] is None
    r = body["rounds"][0]
    assert len(r["clients"]) == 10
    assert r["attackers"] is None and r["recall"] is None and r["honest_fpr"] is None
    assert all(x["actual"] is None and x["attacking"] is None for x in r["clients"])
    assert body["first_detection_round"] is None


def test_settings_and_measured_accuracy_come_from_the_run(runs: Path) -> None:
    label = runs / "synth" / "_labels" / "round-000.json"
    doc = json.loads(label.read_text())
    doc["attack"] = {"name": "backdoor", "trigger": "cf", "noise_sigma": 0.01, "flip_scale": 1.0}
    label.write_text(json.dumps(doc))
    (runs / "synth" / "results.json").write_text(
        json.dumps([{"round_id": "round-001", "cta": 0.88, "asr": 0.05}])
    )
    body = _get(runs)
    assert body["attacks"] == [{"name": "backdoor", "settings": {"trigger": "cf"}}]
    assert [(r["cta"], r["asr"]) for r in body["rounds"]] == [
        (None, None),
        (0.88, 0.05),
        (None, None),
    ]


def test_a_round_no_firewall_judged_is_listed_empty(runs: Path) -> None:
    (runs / "synth" / "round-002" / "round_result.json").unlink()
    last = _get(runs)["rounds"][-1]
    assert last["round_id"] == "round-002" and last["clients"] == [] and last["recall"] is None


def test_a_studio_run_this_database_does_not_know_has_no_ground_truth(runs: Path) -> None:
    (runs / "studio").mkdir()
    shutil.copytree(runs / "field", runs / "studio" / "0123456789abcdef")
    body = _get(runs, "studio--0123456789abcdef")
    assert body["truth"] == "none"


def test_unknown_run_and_role(runs: Path) -> None:
    r = _client(runs).get(f"{V1}/runs/nope/attacks")
    assert r.status_code == 404 and r.json()["type"].endswith("unknown-experiment")
    # the same role as the ground truth overlay, no lower; signed-out callers are refused by the
    # role table (test_auth_i33.py covers every route)
    assert ROUTES["getRunAttacks"] == ROUTES["getEvaluation"] == Role.viewer


def test_a_training_under_way_is_measured_round_by_round(runs: Path) -> None:
    """``results.json`` is written after the last round; on a GPU host that can be hours later. The
    state file holds the measurement of every round as soon as it is done."""
    row = {"round": 0, "round_id": "round-000", "cta": 0.884, "asr": 0.126}
    state = {"rounds": [{"round": 0, "allowed": [], "row": row}], "initial": {"cta": 0.87}}
    (runs / "synth" / "federated_state.json").write_text(json.dumps(state))
    first, second, _ = _get(runs)["rounds"]
    assert (first["cta"], first["asr"]) == (0.884, 0.126) and second["cta"] is None


def test_each_round_brings_the_scores_its_verdicts_rest_on(runs: Path) -> None:
    """The monitor draws a small trace per round: every client's score and the threshold."""
    fixture = Path(__file__).parent / "fixtures" / "runs"
    run = "e2_detection--backdoor-r0_4-a0_5-s0"
    c = _client(fixture)
    r = c.get(f"{V1}/runs/{run}/attacks").json()["rounds"][0]
    base = f"{V1}/experiments/{run}/rounds/{r['round_id']}"
    assert r["threshold"] == c.get(base).json()["result"]["threshold"]
    assert r["threshold"] == {"value": 0.2849, "method": "null p99", "statistic": "projected_peer"}
    assert r["score_key"] == "projected_peer"
    assert {x["client_id"]: x["score"] for x in r["clients"]} == {
        x["client_id"]: x["scores"]["projected_peer"]
        for x in c.get(f"{base}/clients").json()["items"]
    }
    over = [x["client_id"] for x in r["clients"] if x["score"] > r["threshold"]["value"]]
    assert over == [x["client_id"] for x in r["clients"] if x["verdict"] == "QUARANTINE"]


def test_a_round_whose_threshold_is_not_on_a_client_says_which_score_it_brings(runs: Path) -> None:
    """Decision rule v1 compares one number of the whole round with its threshold. The clients'
    spectral scores are still there to draw; ``score_key`` tells that the threshold is not theirs."""
    c = _client(runs)
    rounds = c.get(f"{V1}/runs/synth/attacks").json()["rounds"]
    assert len(rounds) == 3
    for r in rounds:
        listed = c.get(f"{V1}/experiments/synth/rounds/{r['round_id']}/clients").json()["items"]
        assert r["threshold"]["statistic"] == "spectral_ratio"
        assert r["score_key"] == "spectral"
        assert {x["client_id"]: x["score"] for x in r["clients"]} == {
            x["client_id"]: x["scores"].get("spectral") for x in listed
        }
    # a client rejected at Stage 0 was never scored
    unscored = [x["verdict"] for r in rounds for x in r["clients"] if x["score"] is None]
    assert unscored == ["REJECT"]


def test_a_round_that_was_not_judged_or_only_format_checked_has_no_scores(runs: Path) -> None:
    (runs / "synth/round-001/round_result.json").unlink()
    unjudged = _get(runs)["rounds"][1]
    assert unjudged["threshold"] is None and unjudged["clients"] == []
    assert unjudged["score_key"] is None
    synth.write_round(runs / "small", "round-000", seed=3, simulated=True, n=3)
    small = _get(runs, "small")["rounds"][0]
    assert [x["verdict"] for x in small["clients"]] == ["ALLOW"] * 3
    assert small["score_key"] is None and all(x["score"] is None for x in small["clients"])


def test_a_run_without_a_firewall_still_says_who_attacked(runs: Path) -> None:
    """The vulnerability runs measure what an attack does when nobody checks. Their labels exist:
    to answer "no ground truth" for them was wrong."""
    for rid in ("round-000", "round-001", "round-002"):
        (runs / "synth" / rid / "round_result.json").unlink()
    (runs / "synth" / "audit.jsonl").unlink()
    body = _get(runs)
    assert body["truth"] == "simulator_labels"
    assert [a["name"] for a in body["attacks"]] == ["backdoor"]
    for r in body["rounds"]:
        assert r["clients"] == [] and r["attackers"] == len(synth.ATTACKERS)
        # nothing was judged, so nothing was caught or missed
        assert r["recall"] is None and r["recall_count"] is None
        assert r["honest_fpr"] is None and r["honest_fpr_count"] is None
    assert body["first_detection_round"] is None and body["rounds_to_detection"] is None


def test_labels_beside_a_round_that_is_not_simulated_are_never_counted(runs: Path) -> None:
    labels = runs / "field" / "_labels"
    labels.mkdir()
    (labels / "round-000.json").write_text(
        json.dumps({"round_id": "round-000", "labels": {"client-01": "backdoor"}})
    )
    (runs / "field" / "round-000" / "round_result.json").unlink()
    (runs / "field" / "audit.jsonl").unlink()
    body = _get(runs, "field")
    assert body["truth"] == "none" and body["attacks"] == []
    assert body["rounds"][0]["attackers"] is None


def test_a_studio_round_under_way_says_how_many_attack(runs: Path) -> None:
    """Its verdicts are not written yet; "0 attackers" would be wrong."""
    (runs / "synth" / "round-002" / "round_result.json").unlink()
    truth = StudioRoundTruth(
        attackers={"client-01": "backdoor", "client-04": "noise"},
        attacking=frozenset({"client-01"}),
        recall=None,
        honest_fpr=None,
        cta=None,
        asr=None,
    )
    index = RunIndex(runs, ttl_s=0.0)
    body = run_attacks(index, "synth", StudioTruth(definition="d", rounds={"round-002": truth}))
    last = body.rounds[-1]
    assert last.clients == [] and last.attackers == 2
    assert [a.name for a in body.attacks] == ["backdoor", "noise"]


def test_viewers_share_the_work_until_something_changes(
    runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    looked: list[str] = []
    real = service.clients

    def counted(*a: Any) -> Any:
        looked.append(a[2])
        return real(*a)

    monkeypatch.setattr(service, "clients", counted)
    index = RunIndex(runs, ttl_s=3600.0)
    first = run_attacks(index, "synth", None)
    once = len(looked)
    assert once and run_attacks(index, "synth", None) == first and len(looked) == once
    # the stake comes from the chain and may change at any time
    stake = RunStake(
        settled_rounds=1, rounds=3, lost={}, confiscated="0", burned="0", redistributed="0"
    )
    assert run_attacks(index, "synth", None, stake) == first.model_copy(update={"stake": stake})
    assert run_attacks(index, "synth", None).stake is None and len(looked) == once
    # a session's roles and rates come from the database
    truth = StudioRoundTruth(
        attackers={"client-01": "noise"},
        attacking=frozenset({"client-01"}),
        recall=1.0,
        honest_fpr=0.0,
        cta=None,
        asr=None,
    )
    session = StudioTruth(definition="d", rounds={"round-000": truth})
    assert [a.name for a in run_attacks(index, "synth", session).attacks] == ["noise"]
    assert run_attacks(index, "synth", None) == first
    # a new round in the runs folder
    shutil.rmtree(runs / "synth" / "round-002")
    index.invalidate()
    assert len(run_attacks(index, "synth", None).rounds) == 2
