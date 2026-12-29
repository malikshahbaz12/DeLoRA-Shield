"""A rate comes with the count it was made from and its 95% interval (N-2, N-3).

The expected intervals are the ones printed in docs/results/RESULTS.md for the same counts, which
an independent script wrote; the API must not disagree with the report.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.settings import Settings

sys.path.insert(0, str(Path(__file__).parent))
import synth
from conftest import running_worker
from test_studio_i29 import S, _settings, bad, honest, new_scenario, wait_settled

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
ACTIVE = "fda67628900dbe1ee817b414025b99f7706d83ea436d7de716f1806066a5800d"  # policy 0.3.0


def _client(runs: Path) -> TestClient:
    return TestClient(
        create_app(
            Settings(
                RUNS_DIR=runs,
                POLICIES_DIR=REPO / "policies",
                GATES_FILE=REPO / "experiments" / "gates.yaml",
                INDEX_TTL_S=0.0,
            )
        )
    )


def _row(ratio: float, tp: int, fn: int, fp: int, tn: int, **more: Any) -> dict[str, Any]:
    counts = {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "rejected": 0}
    return {"ratio": ratio, "policy_hash": ACTIVE, "stage1_seconds": 0.1, **counts, **more}


def _write(runs: Path, experiment: str, rows: list[dict[str, Any]]) -> None:
    (runs / experiment).mkdir(parents=True, exist_ok=True)
    (runs / experiment / "results.json").write_text(json.dumps(rows))


#: What the held-out runs counted at 20, 40 and 60% attackers, three rounds each.
HELD_OUT = [
    *(_row(0.2, tp, 4 - tp, 0, 16) for tp in (3, 3, 2)),
    *(_row(0.4, tp, 8 - tp, 0, 12) for tp in (7, 7, 7)),
    *(_row(0.6, tp, 12 - tp, 0, 8) for tp in (12, 11, 11)),
]


def _interval(count: dict[str, Any]) -> str:
    return f"{count['k'] / count['n']:.1%} [{count['low'] * 100:.1f}, {count['high'] * 100:.1f}]"


@pytest.fixture
def results(tmp_path: Path) -> dict[str, Any]:
    _write(tmp_path, "e2_holdout", HELD_OUT)
    _write(tmp_path, "e1_null_holdout", [_row(0.0, 0, 0, 0, 20) for _ in range(9)])
    _write(tmp_path, "e3_noniid", [_row(0.4, 5, 3, 1, 11), _row(0.4, 5, 3, 1, 11)])
    _write(
        tmp_path,
        "m2_vulnerability",
        [{"aggregator": "fedavg", "ratio": 0.4, "round": 3, "cta": 0.892, "asr": 0.998}],
    )
    _write(
        tmp_path,
        "p2_08_compare_backdoor",
        [
            {
                **{"attack": "backdoor", "ratio": 0.2, "arm": arm, "seed": seed, "asr": 0.03},
                **{"cta": 0.89, "n_clients": 20, "n_attackers": 4, **left_out},
            }
            for arm, per_round in (
                ("fedavg", [{"excluded_attackers": None, "excluded_honest": None}] * 3),
                (
                    "firewall_trimmed_mean",
                    [
                        {"excluded_attackers": k, "excluded_honest": 0, "recall": k / 4, "fpr": 0.0}
                        for k in (3, 3, 2)
                    ],
                ),
                (
                    "krum",
                    [
                        {"excluded_attackers": 4, "excluded_honest": 4, "recall": 1.0, "fpr": 0.25}
                        for _ in range(3)
                    ],
                ),
            )
            for seed, left_out in enumerate(per_round)
        ],
    )
    body: dict[str, Any] = _client(tmp_path).get(f"{V1}/results").json()
    return body


def test_a_gate_names_its_count_and_interval(results: dict[str, Any]) -> None:
    gates = {g["id"]: g for g in results["gates"]}
    worst = gates["e2_holdout_recall"]
    assert worst["measured"] == pytest.approx(8 / 12) and worst["ratio"] == 0.2
    assert (worst["count"]["k"], worst["count"]["n"], worst["rounds"]) == (8, 12, 3)
    assert _interval(worst["count"]) == "66.7% [39.1, 86.2]"
    null = gates["null_holdout_fpr"]
    assert (null["count"]["k"], null["count"]["n"], null["rounds"]) == (0, 180, 9)
    assert _interval(null["count"]) == "0.0% [0.0, 2.1]"
    assert null["ratio"] is None, "pooled over every ratio"
    skewed = gates["noniid_honest_fpr"]
    assert (skewed["count"]["k"], skewed["count"]["n"], skewed["rounds"]) == (2, 24, 2)


def test_a_gate_without_a_countable_rate_does_not_invent_one(results: dict[str, Any]) -> None:
    gates = {g["id"]: g for g in results["gates"]}
    slowest = gates["stage1_time"]
    assert slowest["count"] is None and slowest["rounds"] == 20, "9 + 9 + 2 rounds were timed"
    attacked = gates["baseline_fedavg_asr_40"]
    assert attacked["measured"] == 0.998 and attacked["count"] is None
    assert attacked["rounds"] is None and attacked["ratio"] == 0.4
    missing = gates["firewall_asr_40"]
    assert (missing["count"], missing["rounds"], missing["ratio"]) == (None, None, None)


@pytest.mark.parametrize(
    ("asr", "config", "count"),
    [
        (0.998, {"simulation": {"eval_trigger_samples": 500}}, (499, 500)),
        (0.998, {"simulation": {"eval_trigger_samples": 300}}, None),  # 299.4 texts: another sample
        (0.998, {"simulation": {}}, None),
        (0.998, {"simulation": None}, None),
        (0.998, {"simulation": {"eval_trigger_samples": "500"}}, None),
        (0.0, {"simulation": {"eval_trigger_samples": 500}}, (0, 500)),
    ],
)
def test_the_sample_behind_the_baseline_is_the_one_its_own_config_names(
    tmp_path: Path, asr: float, config: dict[str, Any], count: tuple[int, int] | None
) -> None:
    row = {"aggregator": "fedavg", "ratio": 0.4, "round": 3, "cta": 0.892, "asr": asr}
    _write(tmp_path, "m2_vulnerability", [row])
    manifest = tmp_path / "m2_vulnerability" / "manifest.json"
    manifest.write_text(json.dumps({"config": config}))
    gates = _client(tmp_path).get(f"{V1}/results").json()["gates"]
    got = next(g["count"] for g in gates if g["id"] == "baseline_fedavg_asr_40")
    assert (None if got is None else (got["k"], got["n"])) == count


def test_a_gate_says_what_it_measures_and_the_results_say_by_which_policy(
    results: dict[str, Any],
) -> None:
    assert {g["id"]: g["metric"] for g in results["gates"]} == {
        "stage1_time": "stage1_seconds",
        "baseline_fedavg_asr_40": "asr",
        "firewall_asr_40": None,
        "noniid_honest_fpr": "honest_fpr",
        "null_holdout_fpr": "honest_fpr",
        "e2_holdout_recall": "recall",
        "e2_holdout_fpr": "honest_fpr",
    }
    assert results["policy_version"] == "0.3.0", "the policy whose rows count as the firewall"


def test_results_without_gates_still_name_the_policy_their_lines_belong_to(tmp_path: Path) -> None:
    app = create_app(
        Settings(RUNS_DIR=tmp_path, POLICIES_DIR=REPO / "policies", GATES_FILE=tmp_path / "none")
    )
    body = TestClient(app).get(f"{V1}/results").json()
    assert (body["gates"], body["policy_version"]) == ([], "0.3.0")


def test_a_point_of_a_line_names_its_count(results: dict[str, Any]) -> None:
    series = {s["id"]: s for s in results["series"]}
    recall = [p["count"] for p in series["e2_holdout:recall"]["points"]]
    assert [(c["k"], c["n"]) for c in recall] == [(8, 12), (21, 24), (34, 36)]
    assert [_interval(c) for c in recall] == [
        "66.7% [39.1, 86.2]",
        "87.5% [69.0, 95.7]",
        "94.4% [81.9, 98.5]",
    ]
    false_alarms = [p["count"] for p in series["e2_holdout:honest_fpr"]["points"]]
    assert [_interval(c) for c in false_alarms] == [
        "0.0% [0.0, 7.4]",
        "0.0% [0.0, 9.6]",
        "0.0% [0.0, 13.8]",
    ]
    precision = [p["count"] for p in series["e2_holdout:precision"]["points"]]
    assert [(c["k"], c["n"]) for c in precision] == [(8, 8), (21, 21), (34, 34)]
    for s in results["series"]:
        if s["y_unit"] != "ratio" or s["id"].startswith("m2_vulnerability"):
            assert all(p["count"] is None for p in s["points"]), s["id"]


def test_a_method_that_leaves_nobody_out_has_no_count(results: dict[str, Any]) -> None:
    cells = {c["arm"]: c for c in results["comparisons"]}
    shield, krum = cells["firewall_trimmed_mean"], cells["krum"]
    assert _interval(shield["recall_count"]) == "66.7% [39.1, 86.2]"
    assert _interval(shield["honest_fpr_count"]) == "0.0% [0.0, 7.4]"
    assert _interval(krum["recall_count"]) == "100.0% [75.8, 100.0]"
    assert _interval(krum["honest_fpr_count"]) == "25.0% [14.9, 38.8]"
    assert cells["fedavg"]["recall_count"] is None
    assert cells["fedavg"]["honest_fpr_count"] is None


def test_the_attack_monitor_counts_like_the_evaluation(tmp_path: Path) -> None:
    runs = synth.build(tmp_path / "runs")
    c = _client(runs)
    rounds = c.get(f"{V1}/runs/synth/attacks").json()["rounds"]
    for r in rounds:
        ev = c.get(f"{V1}/experiments/synth/rounds/{r['round_id']}/evaluation").json()
        caught, alarms = r["recall_count"], r["honest_fpr_count"]
        assert (caught["k"], caught["n"]) == (ev["tp"], ev["tp"] + ev["fn"]) == (3, 3)
        assert (alarms["k"], alarms["n"]) == (ev["fp"], ev["fp"] + ev["tn"])
    assert rounds[2]["honest_fpr_count"]["n"] == 6, "the rejected client is counted in neither"
    field = c.get(f"{V1}/runs/field/attacks").json()["rounds"][0]
    assert field["recall_count"] is None and field["honest_fpr_count"] is None


def test_the_attack_monitor_counts_like_the_scoreboard(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    nodes = [*(honest(f"node-{i:02d}") for i in range(6)), bad("ring-01"), bad("ring-02")]
    with TestClient(create_app(settings)) as c, running_worker(settings):
        scenario = new_scenario(c, rounds=1)["id"]
        for node in nodes:
            assert c.post(f"{S}/scenarios/{scenario}/nodes", json=node).status_code == 201
        sid = c.post(f"{S}/sessions", json={"scenario_id": scenario}).json()["id"]
        assert c.post(f"{S}/sessions/{sid}/step").status_code == 202
        wait_settled(c, sid)
        matrix = c.get(f"{S}/sessions/{sid}/scoreboard").json()["rounds"][0]["matrix"]
        shown = c.get(f"{V1}/runs/studio--{sid}/attacks").json()["rounds"][0]
    caught, alarms = shown["recall_count"], shown["honest_fpr_count"]
    assert (caught["k"], caught["n"]) == (matrix["malicious_excluded"], 2)
    assert (alarms["k"], alarms["n"]) == (matrix["honest_excluded"], 6)
