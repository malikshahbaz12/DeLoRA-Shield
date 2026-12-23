"""One file that cannot be read never hides the rest.

* A round judged by a measurement policy has no threshold a number can show (T3.7). Its file did not
  fit the schema, and because the list of runs reads every round, that one round turned the list of
  ALL runs into a 500: the first TinyLlama calibration run would have emptied the console.
* A power cut leaves half a file or half a line behind. The other runs, rounds and records stay
  readable, and the console is told what is missing instead of a server error without a reason.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import synth
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.settings import Settings
from delora_common.policy import load_policy, policy_hash

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
#: What the engine writes for a policy with an infinite threshold, and what it wrote before.
MEASURED: dict[str, dict[str, Any]] = {
    "now": {"threshold": None, "measured_only": "projected_peer"},
    "before": {"threshold": {"value": None, "method": "null p99", "statistic": "projected_peer"}},
}


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    """Two runs of one round each; the tests spoil files of ``hurt``."""
    root = tmp_path / "runs"
    synth.write_round(root / "good", "round-000", seed=1, simulated=True)
    synth.write_round(root / "hurt", "round-000", seed=2, simulated=True)
    return root


def _client(runs: Path) -> TestClient:
    settings = Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=0.0)
    return TestClient(create_app(settings), raise_server_exceptions=False)


def _get(c: TestClient, path: str) -> Any:
    r = c.get(f"{V1}{path}")
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"
    return r.json()


def _scored(c: TestClient) -> dict[str, int]:
    return {e["id"]: e["rounds_with_result"] for e in _get(c, "/experiments")["items"]}


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]


# ---------------------------------------------------------------- a round that was only measured


def _measure(log: Path) -> None:
    """Give every record the projected peer score that rule v2 computes."""
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    for i, rec in enumerate(lines):
        rec["scores"]["projected_peer"] = i / 100
    log.write_text("".join(json.dumps(rec) + "\n" for rec in lines))


@pytest.mark.parametrize("fields", MEASURED.values(), ids=MEASURED)
def test_a_measured_round_is_served_with_every_score_and_no_threshold(
    runs: Path, fields: dict[str, Any]
) -> None:
    """A lab PC may still train with the version that wrote it the old way."""
    path = runs / "hurt" / "round-000" / "round_result.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **fields}))
    _measure(runs / "hurt" / "audit.jsonl")
    c = _client(runs)
    assert _scored(c) == {"good": 1, "hurt": 1}
    rnd = "/experiments/hurt/rounds/round-000"
    result = _get(c, rnd)["result"]
    assert (result["threshold"], result["measured_only"]) == (None, "projected_peer")
    assert len(_get(c, f"{rnd}/clients")["items"]) == 10
    assert len(_get(c, f"{rnd}/projection")["points"]) == 10
    point = _get(c, "/experiments/hurt/clients/client-01/history")["items"][0]
    assert (point["threshold"], point["threshold_statistic"]) == (None, "projected_peer")
    (shown,) = _get(c, "/runs/hurt/attacks")["rounds"]
    assert (shown["threshold"], shown["score_key"]) == (None, "projected_peer")
    assert [cell["score"] for cell in shown["clients"]] == [i / 100 for i in range(10)]


# ---------------------------------------------------------------- files that were cut off

BROKEN = {
    "cut off": '{"schema_version": "1.0", "experi',
    "empty": "",
    "another shape": '{"schema_version": "1.0", "rounds": []}',
}


@pytest.mark.parametrize("text", BROKEN.values(), ids=BROKEN)
def test_a_round_file_that_cannot_be_read_hides_only_itself(runs: Path, text: str) -> None:
    (runs / "hurt" / "round-000" / "round_result.json").write_text(text)
    c = _client(runs)
    assert _scored(c) == {"good": 1, "hurt": 0}
    (summary,) = _get(c, "/experiments/hurt/rounds")["items"]
    assert summary["result_available"] is False and summary["n_clients"] == 10
    _get(c, "/runs/hurt/attacks")
    _get(c, "/experiments/hurt/audit")
    for part in ("", "/clients", "/projection"):
        r = c.get(f"{V1}/experiments/hurt/rounds/round-000{part}")
        body = r.json()
        assert r.status_code == 500 and body["type"].endswith(":unreadable-artifact"), part
        assert body["detail"].startswith("round_result.json of round-000 cannot be read: ")
        assert str(runs) not in r.text, "no path of the server"


def test_a_manifest_that_was_cut_off_hides_only_itself(runs: Path) -> None:
    (runs / "hurt" / "round-000" / "manifest.json").write_text('{"kind": "rou')
    c = _client(runs)
    assert _scored(c) == {"good": 1, "hurt": 1}
    (summary,) = _get(c, "/experiments/hurt/rounds")["items"]
    assert summary["created_utc"] is None and summary["result_available"] is True
    _get(c, "/experiments/hurt/rounds/round-000/clients")


def test_results_of_the_other_experiments_stay(runs: Path) -> None:
    default = policy_hash(load_policy(REPO / "policies" / "default.yaml"))
    row = {"variant": "v", "ratio": 0.2, "policy_hash": default, "stage1_seconds": 0.3}
    rows = json.dumps([{**row, "tp": 4, "fp": 0, "fn": 1, "tn": 15, "rejected": 0}])
    for name, text in (("e3_noniid", rows), ("e2_holdout", rows[:60])):
        (runs / name).mkdir()
        (runs / name / "manifest.json").write_text("{}")
        (runs / name / "results.json").write_text(text)
    gates = {g["id"]: g["status"] for g in _get(_client(runs), "/results")["gates"]}
    assert gates["noniid_honest_fpr"] == "pass" and gates["e2_holdout_recall"] == "not_measured"


def test_it_is_said_once_in_the_log_and_the_file_is_read_again_when_it_changes(
    runs: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = runs / "hurt" / "round-000" / "round_result.json"
    whole = path.read_text()
    path.write_text(whole[:200])
    c = _client(runs)
    for _ in range(3):
        assert _scored(c)["hurt"] == 0
    assert _warnings(caplog).count("unreadable artifact") == 1
    path.write_text(whole)
    assert _scored(c)["hurt"] == 1


# ---------------------------------------------------------------- half a line in the audit log


def test_a_half_written_audit_line_is_counted_and_the_others_are_shown(
    runs: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = runs / "hurt" / "audit.jsonl"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([*lines[:9], lines[9][:60], ""]))
    c = _client(runs)
    page = _get(c, "/experiments/hurt/audit")
    assert page["total"] == 9 and page["unreadable"] == [9], "numbered like AuditRecord.line"
    assert _get(c, "/experiments/good/audit")["unreadable"] == []
    assert {p["version"] for p in _get(c, "/policies")["items"]} >= {"0.3.0"}
    assert _warnings(caplog).count("unreadable audit line") == 1


def test_a_run_that_was_cut_off_in_a_record_keeps_its_earlier_rounds(runs: Path) -> None:
    """The power went while the second round was written down; nobody has resumed the run yet."""
    second = synth.write_round(runs / "hurt", "round-001", seed=3, simulated=True)
    (second / "round_result.json").unlink()
    log = runs / "hurt" / "audit.jsonl"
    log.write_text("\n".join(log.read_text().splitlines()[:14])[:-90])
    c = _client(runs)
    shown = _get(c, "/runs/hurt/attacks")["rounds"]
    assert [len(r["clients"]) for r in shown] == [10, 0]
    assert shown[0]["recall_count"]["n"] == len(synth.ATTACKERS), "the ground truth is still there"
    assert _get(c, "/experiments/hurt/rounds/round-000/evaluation")["tp"] is not None
    page = _get(c, "/experiments/hurt/audit")
    assert (page["total"], page["unreadable"]) == (13, [13])
    assert len(_get(c, "/experiments/hurt/clients/client-01/history")["items"]) == 1
