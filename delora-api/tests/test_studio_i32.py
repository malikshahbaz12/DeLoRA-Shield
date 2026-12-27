"""I-32: aggregator comparison, scenario files, run reports and exports.

* import(export(x)) == x, for every preset and for a hand-built scenario using every node field;
  re-importing a changed file reports exactly what changed (dry run) and then applies it.
* A comparison runs one frozen snapshot through every arm: identical seed and roster (asserted
  from the database, round by round, and by the round-0 update hashes on disk); baseline arms run
  no firewall, record no verdicts and stay out of the run index; a tampered arm fails.
* The report contains every hash in every round manifest (and the manifest, result, adapter and
  policy hashes); the CSV/JSONL exports equal the API's own numbers.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from delora_api.app import create_app
from delora_api.db.models import SessionRound, StudioSession
from delora_api.readers import file_sha256
from delora_api.studio import portable
from delora_api.studio.compare import ARMS, DEFAULT_ARM_IDS, trimmed_beta
from delora_api.studio.presets import PRESETS
from delora_common.config import SimulationSettings

sys.path.insert(0, str(Path(__file__).parent))
from conftest import running_worker
from test_studio_i29 import ROLE_WORDS, S, _settings, bad, honest, new_scenario

ARM_IDS = [a.id for a in ARMS]


@pytest.fixture
def client(tmp_path: Path) -> Any:
    with TestClient(create_app(_settings(tmp_path / "runs"))) as c:
        yield c


def export(c: TestClient, sid: str) -> str:
    r = c.get(f"{S}/scenarios/{sid}/export")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/yaml")
    assert r.headers["content-disposition"].startswith("attachment;")
    return r.text


def settings_and_nodes(sc: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return {k: sc[k] for k in portable.SETTINGS}, sc["nodes"]


# ---------------------------------------------------------------- scenario files


def rich_scenario(c: TestClient) -> dict[str, Any]:
    """Every node field away from its default."""
    sc = new_scenario(
        c, name='Rich: ünïcode & quotes "x"', description="line 1\nline 2", seed=41, rounds=7
    )
    sid = sc["id"]
    nodes = [
        honest(
            "zeta",
            join_round=1,
            leave_round=5,
            profile={"sample_count": 321, "data_profile": {"kind": "dirichlet", "alpha": 0.1}},
        ),
        honest("alpha"),
        bad(
            "m-1",
            ring="ring-b",
            start_round=2,
            attack_params={"trigger": "zz", "poison_fraction": 0.5, "trigger_placement": "random"},
        ),
        bad(
            "m-2",
            ring="ring-b",
            start_round=2,
            attack_params={"trigger": "zz", "poison_fraction": 0.5, "trigger_placement": "random"},
        ),
        {
            "node_id": "n-1",
            "designated_role": "malicious",
            "profile": {"attack": "noise", "attack_params": {"noise_sigma": 0.02}},
        },
    ]
    for n in nodes:
        assert c.post(f"{S}/scenarios/{sid}/nodes", json=n).status_code == 201
    got: dict[str, Any] = c.get(f"{S}/scenarios/{sid}").json()
    return got


def test_import_of_export_is_identity_for_every_preset_and_a_rich_scenario(
    client: TestClient,
) -> None:
    c = client
    originals = [rich_scenario(c)]
    for pid, preset in PRESETS.items():
        r = c.post(f"{S}/presets/{pid}/instantiate", json={"mode": "synthetic", "seed": 5})
        if r.status_code == 409:  # needs Stage 2 on this engine
            continue
        assert r.status_code == 201, (pid, r.text)
        originals.append(r.json())
        del preset
    assert len(originals) > 2
    for x in originals:
        text = export(c, x["id"])
        doc = yaml.safe_load(text)
        assert doc["schema_version"] == portable.SCHEMA_VERSION and doc["kind"] == portable.KIND
        before = len(c.get(f"{S}/scenarios").json()["items"])
        dry = c.post(f"{S}/scenarios/import", json={"yaml": text, "dry_run": True})
        assert dry.status_code == 200 and dry.json()["scenario"] is None
        assert len(c.get(f"{S}/scenarios").json()["items"]) == before
        r = c.post(f"{S}/scenarios/import", json={"yaml": text})
        assert r.status_code == 201, r.text
        res = r.json()
        assert res["applied"] is True
        y = res["scenario"]
        assert y["id"] != x["id"]
        # import(export(x)) == x: settings and every node, field by field and in order
        assert settings_and_nodes(y) == settings_and_nodes(x)
        assert y["warnings"] == x["warnings"]
        # and the file is a fixed point
        assert export(c, y["id"]) == text
        # a new scenario: every node "added"
        assert res["diff"]["added"] == [n["node_id"] for n in x["nodes"]]
        assert res["diff"]["settings"] == [] and res["diff"]["removed"] == []


def test_reimport_reports_the_diff_then_applies_it(client: TestClient) -> None:
    c = client
    x = rich_scenario(c)
    doc = yaml.safe_load(export(c, x["id"]))
    doc["scenario"]["rounds"] = 9
    doc["scenario"]["name"] = "Renamed"
    doc["nodes"] = [n for n in doc["nodes"] if n["node_id"] != "alpha"]
    doc["nodes"][0]["profile"]["sample_count"] = 400  # zeta
    doc["nodes"].append({"node_id": "new-1", "designated_role": "honest"})
    text = yaml.safe_dump(doc, sort_keys=False)

    r = c.post(f"{S}/scenarios/{x['id']}/import", json={"yaml": text, "dry_run": True})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["applied"] is False and d["scenario"] is None
    assert d["diff"]["settings"] == [
        {"field": "name", "before": x["name"], "after": "Renamed"},
        {"field": "rounds", "before": 7, "after": 9},
    ]
    assert d["diff"]["added"] == ["new-1"] and d["diff"]["removed"] == ["alpha"]
    assert d["diff"]["changed"] == [{"node_id": "zeta", "fields": ["profile.sample_count"]}]
    assert d["diff"]["unchanged"] == 3
    # a dry run changes nothing
    assert c.get(f"{S}/scenarios/{x['id']}").json() == x

    r = c.post(f"{S}/scenarios/{x['id']}/import", json={"yaml": text})
    assert r.status_code == 200 and r.json()["applied"] is True
    after = c.get(f"{S}/scenarios/{x['id']}").json()
    assert after["rounds"] == 9 and after["name"] == "Renamed"
    assert [n["node_id"] for n in after["nodes"]] == [n["node_id"] for n in doc["nodes"]]
    assert yaml.safe_load(export(c, x["id"]))["nodes"] == [
        yaml.safe_load(export(c, after["id"]))["nodes"][i] for i in range(len(doc["nodes"]))
    ]
    # re-importing the same file again: nothing to change
    d2 = c.post(
        f"{S}/scenarios/{x['id']}/import", json={"yaml": export(c, x["id"]), "dry_run": True}
    ).json()["diff"]
    assert d2["settings"] == d2["added"] == d2["removed"] == d2["changed"] == []


@pytest.mark.parametrize(
    ("text", "slug", "needle"),
    [
        ("{{{ not yaml", "invalid-scenario-file", "not valid YAML"),
        ("- a\n- b\n", "invalid-scenario-file", "mapping"),
        ("schema_version: 2\nkind: delora-studio-scenario\n", "unsupported-schema-version", "2"),
        ("schema_version: 1\nkind: other\n", "invalid-scenario-file", "kind"),
        (
            "schema_version: 1\nkind: delora-studio-scenario\nscenario: {name: x}\nextra: 1\n",
            "invalid-scenario-file",
            "extra",
        ),
        (
            "schema_version: 1\nkind: delora-studio-scenario\nscenario: {name: x, rounds: 99}\n",
            "invalid-scenario-file",
            "scenario.rounds",
        ),
        (
            "schema_version: 1\nkind: delora-studio-scenario\nscenario: {name: x}\n"
            "nodes: [{node_id: a, designated_role: honest, profile: {sample_count: 5}}]\n",
            "invalid-scenario-file",
            "nodes[0].profile.sample_count",
        ),
        (
            "schema_version: 1\nkind: delora-studio-scenario\nscenario: {name: x}\n"
            "nodes: [{node_id: a, designated_role: honest}, {node_id: a, designated_role: honest}]\n",
            "invalid-roster",
            "",
        ),
        ("!!python/object/apply:os.system ['true']\n", "invalid-scenario-file", "not valid YAML"),
    ],
)
def test_import_rejects_invalid_files(
    client: TestClient, text: str, slug: str, needle: str
) -> None:
    r = client.post(f"{S}/scenarios/import", json={"yaml": text})
    assert r.status_code == 422, r.text
    assert (
        client.post(f"{S}/scenarios/import", json={"yaml": text, "dry_run": True}).status_code
        == 422
    )
    assert r.json()["type"].endswith(slug)
    assert needle in r.json()["detail"]
    assert client.get(f"{S}/scenarios").json()["items"] == []


def test_import_enforces_the_node_limit(client: TestClient) -> None:
    nodes = [{"node_id": f"n-{i:03d}", "designated_role": "honest"} for i in range(61)]
    text = yaml.safe_dump(
        {"schema_version": 1, "kind": portable.KIND, "scenario": {"name": "big"}, "nodes": nodes}
    )
    r = client.post(f"{S}/scenarios/import", json={"yaml": text})
    assert r.status_code == 422 and r.json()["type"].endswith("limit-exceeded")


# ---------------------------------------------------------------- capabilities


def test_capabilities_list_the_comparison_arms(client: TestClient) -> None:
    arms = client.get("/api/v1/capabilities").json()["studio"]["comparison_arms"]
    assert [a["id"] for a in arms] == ARM_IDS
    beta = SimulationSettings.model_fields["trimmed_beta"].default
    assert trimmed_beta() == beta
    for a in arms:
        assert a["trimmed_beta"] == (beta if a["aggregator"] == "trimmed_mean" else None)
    assert [a["firewall"] for a in arms] == [False, False, False, True] + [False] * 4 + [True]
    assert ARM_IDS[:4] == DEFAULT_ARM_IDS  # the I-32 arms; P2-08 baselines are opt-in


# ---------------------------------------------------------------- comparison


def ring_scenario(c: TestClient, rounds: int = 3) -> dict[str, Any]:
    sc = new_scenario(c, name="Compare", seed=11, rounds=rounds)
    sid = sc["id"]
    c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": 12, "id_prefix": "node"})
    r = c.post(
        f"{S}/scenarios/{sid}/nodes/bulk",
        json={
            "count": 8,
            "id_prefix": "peer",
            "designated_role": "malicious",
            "profile": {"attack": "backdoor", "ring_id": "ring-a"},
        },
    )
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


def wait_comparison(c: TestClient, cid: str, timeout: float = 120.0) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        cmp: dict[str, Any] = c.get(f"{S}/comparisons/{cid}").json()
        if cmp["status"] != "running":
            return cmp
        time.sleep(0.1)
    raise AssertionError(f"comparison {cid} did not finish")


def test_comparison_runs_every_arm_on_the_identical_roster_and_seed(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    settings = _settings(runs)
    app = create_app(settings)
    with TestClient(app) as c, running_worker(settings):
        sc = ring_scenario(c)
        r = c.post(f"{S}/comparisons", json={"scenario_id": sc["id"]})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        cmp = wait_comparison(c, cid)
        assert cmp["status"] == "finished", cmp
        assert cmp["identical"] is True
        assert [a["arm"]["id"] for a in cmp["arms"]] == DEFAULT_ARM_IDS
        assert cmp["metrics"] == ["detection"] and "Synthetic mode" in cmp["note"]
        assert (cmp["n_nodes"], cmp["n_malicious"], cmp["seed"]) == (20, 8, 11)

        # identical seed and roster, asserted from the database: snapshots and every round
        db = app.state.db
        sids = [a["session"]["id"] for a in cmp["arms"]]
        with db.session() as s:
            snaps = [s.get(StudioSession, sid).snapshot for sid in sids]
            rosters = {
                sid: [
                    r.roster
                    for r in s.execute(
                        select(SessionRound)
                        .where(SessionRound.session_id == sid)
                        .order_by(SessionRound.round_index)
                    ).scalars()
                ]
                for sid in sids
            }
        for snap in snaps:
            assert snap["scenario"] == snaps[0]["scenario"]
            assert snap["scenario"]["seed"] == 11
            assert snap["initial_roster"] == snaps[0]["initial_roster"]
        first = rosters[sids[0]]
        assert len(first) == 3
        for sid in sids[1:]:
            assert rosters[sid] == first
        # ... and on disk: the same round-0 updates went into every arm
        dirs = {}
        for a in cmp["arms"]:
            sid = a["session"]["id"]
            base = runs / "studio" / ("" if a["arm"]["firewall"] else "_baseline") / sid
            dirs[a["arm"]["id"]] = base
            assert (base / "round-000" / "manifest.json").is_file()
        declared = {
            arm: json.loads((d / "round-000" / "manifest.json").read_text())["declared_sha256"]
            for arm, d in dirs.items()
        }
        assert len({json.dumps(v, sort_keys=True) for v in declared.values()}) == 1

        by_arm = {a["arm"]["id"]: a for a in cmp["arms"]}
        for arm_id in ("fedavg", "median", "trimmed_mean"):
            a = by_arm[arm_id]
            assert a["session"]["experiment_id"] is None
            assert a["matrix"]["malicious_excluded"] == a["matrix"]["honest_excluded"] == 0
            assert a["matrix"]["malicious_merged"] == 8 * 3
            assert a["recall"] == 0.0
            for rr in c.get(f"{S}/sessions/{a['session']['id']}/rounds").json()["items"]:
                assert rr["verdict_counts"] == {} and rr["experiment_id"] is None
                assert all(n["verdict"] is None and n["merged"] for n in rr["nodes"])
            agg = json.loads((dirs[arm_id] / "round-000" / "lab_aggregate.json").read_text())
            assert agg["method"].startswith(arm_id) and "no firewall" in agg["method"]
            assert not (dirs[arm_id] / "round-000" / "round_result.json").exists()
        fw = by_arm["firewall_trimmed_mean"]
        assert fw["session"]["experiment_id"] == f"studio--{fw['session']['id']}"
        assert fw["matrix"]["malicious_excluded"] + fw["matrix"]["malicious_merged"] == 24
        agg = json.loads(
            (dirs["firewall_trimmed_mean"] / "round-000" / "lab_aggregate.json").read_text()
        )
        assert agg["method"] == f"trimmed_mean (engine aggregator, beta {trimmed_beta()})"
        # baseline arms are not runs: only the firewall arm is in the index
        exps = [e["id"] for e in c.get("/api/v1/experiments").json()["items"]]
        assert fw["session"]["experiment_id"] in exps
        assert not any(a["session"]["id"] in e for a in cmp["arms"][:3] for e in exps)
        # an arm's roster cannot be edited (it would no longer be comparable)
        r = c.post(f"{S}/sessions/{sids[0]}/nodes", json=honest("late"))
        assert r.status_code == 409 and r.json()["type"].endswith("comparison-arm")
        # role isolation holds for every arm's files (scope lock 6)
        for d in dirs.values():
            for f in d.rglob("*"):
                if f.is_file() and f.suffix in (".json", ".jsonl", ".yaml"):
                    text = f.read_text(encoding="utf-8")
                    for w in ROLE_WORDS:
                        assert w not in text.replace("ring-a", ""), (f, w)
        listed = c.get(f"{S}/comparisons").json()["items"]
        assert [x["id"] for x in listed] == [cid]


def test_client_level_baseline_arms(tmp_path: Path) -> None:
    """P2-08 arms in the Studio (synthetic): Multi-Krum and FoolsGold merge a subset and record
    each client's weight; FoolsGold's history spans the arm's rounds."""
    runs = tmp_path / "runs"
    settings = _settings(runs)
    app = create_app(settings)
    with TestClient(app) as c, running_worker(settings):
        sc = ring_scenario(c, rounds=2)
        r = c.post(
            f"{S}/comparisons",
            json={"scenario_id": sc["id"], "arms": ["fedavg", "krum", "foolsgold"]},
        )
        assert r.status_code == 201, r.text
        cmp = wait_comparison(c, r.json()["id"])
        assert cmp["status"] == "finished", cmp
        by_arm = {a["arm"]["id"]: a for a in cmp["arms"]}
        for arm_id in ("krum", "foolsgold"):
            a = by_arm[arm_id]
            assert a["session"]["experiment_id"] is None
            base = runs / "studio" / "_baseline" / a["session"]["id"]
            rounds = c.get(f"{S}/sessions/{a['session']['id']}/rounds").json()["items"]
            assert len(rounds) == 2
            for i, rr in enumerate(rounds):
                agg = json.loads((base / f"round-{i:03d}" / "lab_aggregate.json").read_text())
                assert agg["method"].startswith(arm_id) and "no firewall" in agg["method"]
                assert len(agg["weights"]) == 20
                merged = {n["submitted_id"] for n in rr["nodes"] if n["merged"]}
                assert merged == set(agg["included"])
                assert {c for c, w in agg["weights"].items() if w > 0} == merged
                assert len(rr["nodes"]) == 20 and all(n["verdict"] is None for n in rr["nodes"])
        # Multi-Krum with n = 20 assumes f = 8 and keeps m = 12 every round
        krum = json.loads(
            (
                runs
                / "studio"
                / "_baseline"
                / by_arm["krum"]["session"]["id"]
                / "round-000"
                / "lab_aggregate.json"
            ).read_text()
        )
        assert len(krum["included"]) == 12 and len(krum["excluded"]) == 8


def test_product_mean_svd_arms(tmp_path: Path) -> None:
    """P2-09 arms: the rank-r SVD of the mean product, with and without the firewall."""
    runs = tmp_path / "runs"
    settings = _settings(runs)
    app = create_app(settings)
    with TestClient(app) as c, running_worker(settings):
        sc = ring_scenario(c, rounds=1)
        arms = ["fedavg", "product_mean_svd", "firewall_product_mean_svd"]
        r = c.post(f"{S}/comparisons", json={"scenario_id": sc["id"], "arms": arms})
        assert r.status_code == 201, r.text
        cmp = wait_comparison(c, r.json()["id"])
        assert cmp["status"] == "finished", cmp
        by_arm = {a["arm"]["id"]: a for a in cmp["arms"]}
        base = runs / "studio" / "_baseline" / by_arm["product_mean_svd"]["session"]["id"]
        agg = json.loads((base / "round-000" / "lab_aggregate.json").read_text())
        assert agg["method"].startswith("product_mean_svd") and "every update" in agg["method"]
        assert 0.0 <= agg["dropped_energy"] < 1.0 and len(agg["included"]) == 20
        fw = by_arm["firewall_product_mean_svd"]
        assert fw["session"]["experiment_id"] == f"studio--{fw['session']['id']}"
        fw_agg = json.loads(
            (runs / "studio" / fw["session"]["id"] / "round-000" / "lab_aggregate.json").read_text()
        )
        assert fw_agg["method"] == "product_mean_svd (engine aggregator)"


def test_an_arm_whose_roster_differs_fails_instead_of_comparing(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    settings = _settings(runs)
    app = create_app(settings)
    with TestClient(app) as c:
        sc = ring_scenario(c, rounds=2)
        cmp = c.post(
            f"{S}/comparisons",
            json={"scenario_id": sc["id"], "arms": ["fedavg", "firewall_trimmed_mean"]},
        ).json()
        assert [a["arm"]["id"] for a in cmp["arms"]] == ["fedavg", "firewall_trimmed_mean"]
        tampered = cmp["arms"][0]["session"]["id"]
        with app.state.db.session() as s:
            ss = s.get(StudioSession, tampered)
            ss.snapshot = {**ss.snapshot, "roster": ss.snapshot["roster"][:-1]}
        assert c.get(f"{S}/comparisons/{cmp['id']}").json()["identical"] is False
        with running_worker(settings):
            out = wait_comparison(c, cmp["id"])
        arms = {a["arm"]["id"]: a["session"] for a in out["arms"]}
        assert arms["fedavg"]["status"] == "failed"
        assert "differs from the comparison" in (arms["fedavg"]["error"] or "")
        assert arms["firewall_trimmed_mean"]["status"] == "finished"
        assert out["status"] == "failed"


def test_comparison_input_errors(client: TestClient) -> None:
    c = client
    sc = ring_scenario(c)
    for arms in (["fedavg"], ["fedavg", "fedavg"], ["fedavg", "nope"], ["fedavg", "fltrust"]):
        r = c.post(f"{S}/comparisons", json={"scenario_id": sc["id"], "arms": arms})
        assert r.status_code == 422, (arms, r.text)
    empty = new_scenario(c)
    r = c.post(f"{S}/comparisons", json={"scenario_id": empty["id"]})
    assert r.status_code == 422 and r.json()["type"].endswith("invalid-roster")
    assert c.get(f"{S}/comparisons/nope").status_code == 404


# ---------------------------------------------------------------- report and exports


def _manifest_hashes(round_dir: Path) -> list[str]:
    m = json.loads((round_dir / "manifest.json").read_text())
    return list(m["declared_sha256"].values())


def test_report_contains_every_hash_and_exports_match_the_api(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    settings = _settings(runs)
    with TestClient(create_app(settings)) as c, running_worker(settings):
        sc = ring_scenario(c)
        cid = c.post(
            f"{S}/comparisons",
            json={"scenario_id": sc["id"], "arms": ["fedavg", "firewall_trimmed_mean"]},
        ).json()["id"]
        cmp = wait_comparison(c, cid)
        plain = c.post(f"{S}/sessions", json={"scenario_id": sc["id"]}).json()["id"]
        c.post(f"{S}/sessions/{plain}/resume")
        end = time.monotonic() + 60
        while c.get(f"{S}/sessions/{plain}").json()["status"] != "finished":
            assert time.monotonic() < end
            time.sleep(0.05)
        targets = [(plain, runs / "studio" / plain, True)] + [
            (
                a["session"]["id"],
                runs
                / "studio"
                / ("" if a["arm"]["firewall"] else "_baseline")
                / a["session"]["id"],
                a["arm"]["firewall"],
            )
            for a in cmp["arms"]
        ]
        for sid, run_dir, firewall in targets:
            r = c.get(f"{S}/sessions/{sid}/report")
            assert r.status_code == 200, r.text
            assert r.headers["content-type"].startswith("text/html")
            page = r.text
            assert page.startswith("<!DOCTYPE html>") and "<script" not in page.lower()
            assert "@page { size: A4" in page and "Simulated" in page
            assert "Designated role (you assigned)" in page
            rounds = sorted(run_dir.glob("round-*"))
            assert len(rounds) == 3
            for rd in rounds:
                for h in _manifest_hashes(rd):
                    assert h in page, (sid, rd.name, h)
                assert file_sha256(rd / "manifest.json") in page
                assert file_sha256(rd / "global_out.safetensors") in page
                if firewall:
                    assert file_sha256(rd / "round_result.json") in page
            if firewall:
                for line in (run_dir / "audit.jsonl").read_text().splitlines():
                    assert json.loads(line)["policy_hash"] in page
            for pkg in ("delora-api", "delora-engine", "python"):
                assert pkg in page
            if sid != plain:
                assert "Aggregator comparison" in page and cid in page
            else:
                # what the rounds recorded, not a fixed sentence: sessions before ADR-019 used FedAvg
                assert "firewall, then trimmed mean (beta 0.2) of the allowed updates" in page
                recorded = run_dir / "round-000" / "lab_aggregate.json"
                kept = recorded.read_text()
                recorded.write_text(
                    kept.replace(
                        "trimmed_mean (engine aggregator, beta 0.2)",
                        "fedavg (engine aggregator, equal weights)",
                    )
                )
                older = c.get(f"{S}/sessions/{sid}/report").text
                assert "FedAvg (round 1) and trimmed mean (beta 0.2) (rounds 2 to 3)" in older
                recorded.write_text(kept)
                assert "Benchmark gates this session touches" in page
                assert "Stage 1 time" in page  # the session measured Stage 1 time

            board = c.get(f"{S}/sessions/{sid}/scoreboard").json()
            r = c.get(f"{S}/sessions/{sid}/export", params={"table": "scoreboard"})
            assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
            assert f"session-{sid}-scoreboard.csv" in r.headers["content-disposition"]
            rows = list(csv.DictReader(io.StringIO(r.text)))
            assert [x["round"] for x in rows] == ["0", "1", "2", "total"]
            assert int(rows[-1]["malicious_merged"]) == board["matrix"]["malicious_merged"]
            for x, b in zip(rows, board["rounds"], strict=False):
                assert int(x["honest_excluded"]) == b["matrix"]["honest_excluded"]

            api_rounds = c.get(f"{S}/sessions/{sid}/rounds").json()["items"]
            r = c.get(f"{S}/sessions/{sid}/export", params={"table": "verdicts", "format": "jsonl"})
            assert r.headers["content-type"].startswith("application/x-ndjson")
            lines = [json.loads(x) for x in r.text.splitlines()]
            expected = [
                (rr["round_index"], n["node_id"], n["verdict"], n["merged"], n["designated_role"])
                for rr in api_rounds
                for n in rr["nodes"]
            ]
            assert [
                (x["round"], x["node_id"], x["verdict"], x["merged"], x["designated_role"])
                for x in lines
            ] == expected
            assert len(lines) == 60
        assert c.get(f"{S}/sessions/nope/report").status_code == 404
        r = c.get(f"{S}/sessions/{plain}/export", params={"table": "nope"})
        assert r.status_code == 422


@pytest.mark.slow
def test_real_mode_comparison_measures_cta_and_asr(tmp_path: Path) -> None:
    """Real mode (tiny DistilBERT config): every arm's merged adapter is evaluated after each
    round. Prints the measured values and the wall time."""
    runs = tmp_path / "runs"
    settings = _settings(runs)
    with TestClient(create_app(settings)) as c, running_worker(settings):
        sc = new_scenario(c, name="Real compare", mode="real", seed=0, rounds=1)
        sid = sc["id"]
        c.post(
            f"{S}/scenarios/{sid}/nodes/bulk",
            json={"count": 4, "id_prefix": "node", "profile": {"sample_count": 200}},
        )
        c.post(
            f"{S}/scenarios/{sid}/nodes/bulk",
            json={
                "count": 2,
                "id_prefix": "peer",
                "designated_role": "malicious",
                "profile": {"attack": "backdoor", "ring_id": "ring-a", "sample_count": 200},
            },
        )
        t0 = time.monotonic()
        cid = c.post(
            f"{S}/comparisons",
            json={"scenario_id": sid, "arms": ["fedavg", "firewall_trimmed_mean"]},
        ).json()["id"]
        cmp = wait_comparison(c, cid, timeout=2400)
        wall = time.monotonic() - t0
        assert cmp["status"] == "finished", cmp
        assert cmp["metrics"] == ["detection", "asr", "cta"]
        for a in cmp["arms"]:
            (r0,) = a["rounds"]
            assert r0["cta"] is not None and 0.0 <= r0["cta"] <= 1.0
            assert r0["asr"] is not None and 0.0 <= r0["asr"] <= 1.0
            print(
                f"\n{a['arm']['id']}: CTA {r0['cta']:.4f} ASR {r0['asr']:.4f} "
                f"malicious merged {a['matrix']['malicious_merged']}"
            )
        print(f"real comparison, 2 arms x 6 nodes x 1 round: {wall:.1f} s")
        fw = next(a for a in cmp["arms"] if a["arm"]["firewall"])
        page = c.get(f"{S}/sessions/{fw['session']['id']}/report").text
        assert "CTA and ASR after every round" in page
