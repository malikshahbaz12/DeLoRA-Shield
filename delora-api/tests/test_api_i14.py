"""I-14 endpoint tests: projection, history, audit pagination, policies, results, evaluation.

Runs are built by ``synth.py`` with the real firewall pipeline in a temporary RUNS_DIR.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from delora_api import results as results_mod
from delora_api.app import create_app
from delora_api.projection import CACHE_FILE, compute
from delora_api.settings import Settings
from delora_common.artifacts import load_artifact

sys.path.insert(0, str(Path(__file__).parent))
import synth

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return synth.build(tmp_path_factory.mktemp("runs"))


def _client(runs: Path, gates: Path | None = None) -> TestClient:
    s = Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=gates or REPO / "experiments" / "gates.yaml",
        INDEX_TTL_S=0.0,
    )
    return TestClient(create_app(s))


@pytest.fixture
def client(runs: Path) -> TestClient:
    return _client(runs)


# ---------------------------------------------------------------- projection


def test_projection_matches_direct_engine_computation(client: TestClient, runs: Path) -> None:
    (runs / "synth/round-002" / CACHE_FILE).unlink(missing_ok=True)
    body = client.get(f"{V1}/experiments/synth/rounds/round-002/projection").json()
    assert body["cache"] == "miss"
    assert body["excluded"] == ["client-09"]  # Stage 0 rejected it: not in the matrix
    assert body["representation"] == "factors" and body["centring"] == "mean"
    ids = [p["client_id"] for p in body["points"]]
    loaded = [load_artifact(runs / f"synth/round-002/updates/{c}.safetensors") for c in ids]
    ref_ids, coords, evr = compute(ids, [t for t, _ in loaded], synth.SPEC_NAME, 8, "mean")
    assert ref_ids == ids
    raw = np.array([p["raw"] for p in body["points"]])
    np.testing.assert_allclose(raw, coords, atol=1e-9, rtol=0)
    np.testing.assert_allclose(body["explained_variance_ratio"], evr, atol=1e-9, rtol=0)
    norm = np.array([p["normalised"] for p in body["points"]])
    assert np.abs(norm).max() == pytest.approx(1.0)
    np.testing.assert_allclose(norm * np.abs(coords).max(), coords, atol=1e-9)
    verdicts = {p["client_id"]: p["verdict"] for p in body["points"]}
    assert {c for c, v in verdicts.items() if v == "QUARANTINE"} == synth.ATTACKERS


def test_projection_is_deterministic_and_cached(
    client: TestClient, runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"{V1}/experiments/synth/rounds/round-000/projection"
    cache = runs / "synth/round-000" / CACHE_FILE
    cache.unlink(missing_ok=True)
    first = client.get(url).json()
    cache.unlink()
    second = client.get(url).json()
    assert first["cache"] == second["cache"] == "miss"
    assert first["points"] == second["points"] and first["input_hash"] == second["input_hash"]

    def not_called(*_: object) -> None:
        raise AssertionError("a cache hit must not compute the projection again")

    # Checked by the call, not by the clock: hit and miss times are a few milliseconds apart.
    monkeypatch.setattr("delora_api.projection.compute", not_called)
    third = client.get(url).json()
    assert third["cache"] == "hit" and third["points"] == first["points"]
    cache.unlink()
    with pytest.raises(AssertionError, match="must not compute"):
        client.get(url)


def test_stale_cache_is_ignored(client: TestClient, runs: Path) -> None:
    url = f"{V1}/experiments/synth/rounds/round-001/projection"
    good = client.get(url).json()
    cache = runs / "synth/round-001" / CACHE_FILE
    doc = json.loads(cache.read_text())
    doc["input_hash"] = "0" * 64
    doc["points"][0]["raw"] = [9.0, 9.0, 9.0]
    cache.write_text(json.dumps(doc))
    again = client.get(url).json()
    assert again["cache"] == "miss" and again["points"] == good["points"]


# ---------------------------------------------------------------- history and audit


def test_history_spans_rounds(client: TestClient) -> None:
    body = client.get(f"{V1}/experiments/synth/clients/client-04/history").json()
    assert [i["round_id"] for i in body["items"]] == ["round-000", "round-001", "round-002"]
    assert {i["verdict"] for i in body["items"]} == {"QUARANTINE"}
    assert all(i["threshold_statistic"] == "spectral_ratio" for i in body["items"])
    assert client.get(f"{V1}/experiments/synth/clients/client-99/history").status_code == 404
    assert client.get(f"{V1}/experiments/synth/clients/..%2Fx/history").status_code == 404


def _all_pages(client: TestClient, query: str, limit: int) -> list[int]:
    lines: list[int] = []
    cursor: int | None = 0
    while cursor is not None:
        page = client.get(f"{V1}/experiments/synth/audit?limit={limit}&cursor={cursor}{query}")
        assert page.status_code == 200
        body = page.json()
        assert len(body["items"]) <= limit
        lines += [i["line"] for i in body["items"]]
        cursor = body["next_cursor"]
    return lines


@pytest.mark.parametrize("limit", [1, 7, 10, 30, 200])
@pytest.mark.parametrize(
    "query", ["", "&verdict=QUARANTINE", "&round=round-001", "&reason_code=S0-10"]
)
def test_pagination_never_skips_or_repeats(client: TestClient, query: str, limit: int) -> None:
    whole = client.get(f"{V1}/experiments/synth/audit?limit=200{query}").json()
    expected = [i["line"] for i in whole["items"]]
    assert whole["next_cursor"] is None
    got = _all_pages(client, query, limit)
    assert got == expected
    assert len(got) == len(set(got))


@pytest.mark.parametrize("limit", [1, 7, 30, 200])
@pytest.mark.parametrize("query", ["", "&verdict=QUARANTINE", "&round=round-001"])
def test_newest_first_is_the_same_log_backwards(client: TestClient, query: str, limit: int) -> None:
    forward = _all_pages(client, query, 200)
    assert _all_pages(client, f"{query}&order=desc", limit) == forward[::-1]
    assert _all_pages(client, f"{query}&order=asc", limit) == forward


def test_the_first_newest_page_is_a_live_tail(runs: Path, tmp_path: Path) -> None:
    """New records stand on top of the first page; an older page keeps its place."""
    copy = Path(shutil.copytree(runs, tmp_path / "runs"))
    client = _client(copy)
    url = f"{V1}/experiments/synth/audit?limit=5&order=desc"
    before = client.get(url).json()
    older = client.get(f"{url}&cursor={before['next_cursor']}").json()
    log = copy / "synth" / "audit.jsonl"
    last = json.loads(log.read_text().splitlines()[-1])
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({**last, "client_id": "client-90"}) + "\n")
    after = client.get(url).json()
    assert after["items"][0]["client_id"] == "client-90"
    assert [i["line"] for i in after["items"][1:]] == [i["line"] for i in before["items"][:-1]]
    again = client.get(f"{url}&cursor={before['next_cursor']}").json()
    assert again["items"] == older["items"]
    assert client.get(f"{V1}/experiments/synth/audit?order=newest").status_code == 422


def test_audit_filters(client: TestClient) -> None:
    def n(q: str) -> int:
        return len(client.get(f"{V1}/experiments/synth/audit?limit=200{q}").json()["items"])

    assert n("") == 30
    assert n("&verdict=QUARANTINE") == 9
    assert n("&verdict=REJECT") == 1
    assert n("&client_id=client-04") == 3
    assert n("&round=round-002&verdict=ALLOW") == 6
    rej = client.get(f"{V1}/experiments/synth/audit?verdict=REJECT").json()["items"][0]
    code = rej["reasons"][0].split(" ", 1)[0]
    assert n(f"&reason_code={code}") == 1
    assert client.get(f"{V1}/experiments/synth/audit?limit=201").status_code == 422
    assert client.get(f"{V1}/experiments/synth/audit?verdict=MAYBE").status_code == 422


def test_audit_pagination_on_shared_sweep_log() -> None:
    """Variant entries read only their own lines from the experiment-wide log."""
    fixture = Path(__file__).parent / "fixtures" / "runs"
    c = _client(fixture)
    exp = "e2_detection--backdoor-r0_4-a0_5-s0"
    whole = c.get(f"{V1}/experiments/{exp}/audit?limit=200").json()
    assert len(whole["items"]) == 200 and whole["next_cursor"] is None  # the fixture holds 200
    tags = {i["run_tag"].split("|")[0] for i in whole["items"]}
    assert tags == {"backdoor-r0.4-a0.5-s0"}
    lines: list[int] = []
    cursor: int | None = 0
    while cursor is not None:
        page = c.get(f"{V1}/experiments/{exp}/audit?limit=33&cursor={cursor}").json()
        lines += [i["line"] for i in page["items"]]
        cursor = page["next_cursor"]
    assert lines == [i["line"] for i in whole["items"]]


# ---------------------------------------------------------------- policies


def test_policies_structured(client: TestClient) -> None:
    items = client.get(f"{V1}/policies").json()["items"]
    by_v = {p["version"]: p for p in items}
    assert by_v["0.3.0"]["active"] and not by_v["0.2.0"]["active"]
    assert by_v["0.2.0"]["hash"].startswith("4ffe9f44d26d")
    detail = client.get(f"{V1}/policies/0.3.0").json()
    assert detail["content"]["stage1"]["decision_rule"] == "v2"
    assert detail["content"]["stage1"]["tau_projected_peer"] == 0.2849
    for bad in ["9.9.9", "latest", "..%2Fdefault", "0.3.0.yaml"]:
        assert client.get(f"{V1}/policies/{bad}").status_code == 404, bad


# ---------------------------------------------------------------- results and gates


@pytest.mark.parametrize("cmp", ["lt", "le", "gt", "ge"])
def test_gate_never_passes_without_measurement(cmp: str) -> None:
    assert results_mod._status(None, 0.0, cmp) == "not_measured"
    assert results_mod._status(None, 1e9, cmp) == "not_measured"


def _results_runs(tmp_path: Path, *, lab: bool) -> Path:
    runs = tmp_path / "runs"
    phash = "fda67628900dbe1ee817b414025b99f7706d83ea436d7de716f1806066a5800d"
    rows = [
        {
            "variant": f"v{r}",
            "ratio": r,
            "policy_hash": phash,
            "stage1_seconds": 0.3,
            "tp": 4,
            "fp": 0,
            "fn": 1,
            "tn": 15,
            "rejected": 0,
        }
        for r in (0.2, 0.4)
    ]
    for exp in ("e3_noniid", "e2_holdout"):
        (runs / exp).mkdir(parents=True)
        (runs / exp / "results.json").write_text(json.dumps(rows))
        (runs / exp / "manifest.json").write_text(json.dumps({"lab": lab}))
    return runs


def test_results_gates_and_series(tmp_path: Path) -> None:
    body = _client(_results_runs(tmp_path, lab=False)).get(f"{V1}/results").json()
    gates = {g["id"]: g for g in body["gates"]}
    assert gates["noniid_honest_fpr"]["measured"] == 0.0
    assert gates["noniid_honest_fpr"]["status"] == "pass"
    assert gates["e2_holdout_recall"]["measured"] == pytest.approx(0.8)
    assert gates["e2_holdout_recall"]["status"] == "pass"
    assert gates["stage1_time"]["measured"] == 0.3
    assert gates["firewall_asr_40"]["status"] == "not_measured"
    assert gates["baseline_fedavg_asr_40"]["measured"] is None
    for g in body["gates"]:
        if g["measured"] is None:
            assert g["status"] == "not_measured"
    recall = next(s for s in body["series"] if s["id"] == "e2_holdout:recall")
    assert [(p["x"], p["y"]) for p in recall["points"]] == [(0.2, 0.8), (0.4, 0.8)]
    assert recall["source"]["results_file"] == "e2_holdout/results.json"
    assert len(recall["source"]["manifest_sha256"]) == 64


def test_results_compare_aggregators_on_the_same_rounds(tmp_path: Path) -> None:
    runs = _results_runs(tmp_path, lab=False)
    exp = runs / "p2_08_compare_backdoor"
    exp.mkdir()
    rows = [
        {"attack": "backdoor", "ratio": 0.4, "arm": arm, "seed": s, "asr": asr, "cta": 0.9, **kw}
        for arm, values, kw in (
            ("firewall_trimmed_mean", (0.02, 0.04), {"recall": 1.0, "fpr": 0.0}),
            ("fedavg", (0.10, 0.20), {"recall": None, "fpr": None}),
            ("median", (0.10, None), {}),
            ("not_an_arm", (0.5, 0.5), {}),
        )
        for s, asr in enumerate(values)
    ]
    (exp / "results.json").write_text(json.dumps(rows))
    cells = {c["arm"]: c for c in _client(runs).get(f"{V1}/results").json()["comparisons"]}
    assert list(cells) == ["fedavg", "median", "firewall_trimmed_mean"]
    fw = cells["firewall_trimmed_mean"]
    assert fw["firewall"] is True and fw["rounds"] == 2
    assert fw["asr"] == {"mean": pytest.approx(0.03), "low": 0.02, "high": 0.04}
    assert fw["honest_fpr"]["mean"] == 0.0
    assert cells["fedavg"]["recall"] is None  # it leaves nobody out: not a recall of 0
    assert cells["median"]["asr"] is None  # one seed not measured: no mean over the other
    (exp / "manifest.json").write_text(json.dumps({"lab": True}))
    assert _client(runs).get(f"{V1}/results").json()["comparisons"] == []


def test_lab_runs_never_in_results(tmp_path: Path) -> None:
    body = _client(_results_runs(tmp_path, lab=True)).get(f"{V1}/results").json()
    assert body["series"] == []
    assert all(g["status"] == "not_measured" for g in body["gates"])
    assert "e2_holdout" not in json.dumps(body["series"])


# ---------------------------------------------------------------- evaluation (ADR-006)


def test_evaluation_overlay_for_simulated_run(client: TestClient) -> None:
    body = client.get(f"{V1}/experiments/synth/rounds/round-002/evaluation").json()
    assert body["overlay"] == "simulation_ground_truth"
    roles = {c["client_id"]: c["role"] for c in body["clients"]}
    assert {c for c, r in roles.items() if r == "backdoor"} == synth.ATTACKERS
    assert (body["tp"], body["fp"], body["fn"], body["rejected"]) == (3, 0, 0, 1)
    assert body["precision"] == 1.0 and body["recall"] == 1.0 and body["honest_fpr"] == 0.0


def test_evaluation_404_when_not_simulated(client: TestClient) -> None:
    r = client.get(f"{V1}/experiments/field/rounds/round-000/evaluation")
    assert r.status_code == 404
    assert r.json()["type"] == "urn:delora-shield:problem:evaluation-unavailable"
    assert "honest" not in r.text


def test_labels_reach_only_the_evaluation_route(client: TestClient, runs: Path) -> None:
    urls = [
        "/experiments",
        "/experiments/synth/rounds",
        "/experiments/synth/rounds/round-000",
        "/experiments/synth/rounds/round-000/clients",
        "/experiments/synth/rounds/round-000/projection",
        "/experiments/synth/clients/client-01/history",
        "/experiments/synth/audit?limit=200",
        "/system",
        "/policies",
    ]
    for u in urls:
        r = client.get(V1 + u)
        assert r.status_code == 200, u
        assert '"honest"' not in r.text and '"backdoor"' not in r.text, u
        assert "simulation_ground_truth" not in r.text, u


def test_i14_endpoints_fast_when_warm(client: TestClient) -> None:
    for u in [
        "/experiments/synth/rounds/round-000/projection",
        "/experiments/synth/clients/client-04/history",
        "/experiments/synth/audit",
        "/policies",
        "/results",
        "/experiments/synth/rounds/round-000/evaluation",
    ]:
        client.get(V1 + u)
        start = time.perf_counter()
        assert client.get(V1 + u).status_code == 200, u
        assert (time.perf_counter() - start) * 1000 < 100, u


def test_unwritable_runs_dir_serves_uncached(tmp_path: Path, runs: Path) -> None:
    ro = tmp_path / "ro"
    shutil.copytree(runs, ro)
    (ro / "synth/round-000" / CACHE_FILE).unlink(missing_ok=True)
    rdir = ro / "synth/round-000"
    rdir.chmod(0o555)
    try:
        body = _client(ro).get(f"{V1}/experiments/synth/rounds/round-000/projection").json()
        assert body["cache"] == "disabled"
    finally:
        rdir.chmod(0o755)
