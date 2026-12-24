"""delora-api tests (I-13). The fixture under tests/fixtures/runs is copied from a real run:
runs/e2_detection/backdoor-r0.4-a0.5-s0 (manifest, round_result, its audit lines for every policy
tag, and its ground-truth file as a trap) plus two m2_vulnerability rounds without firewall runs.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import pytest
import synth
from fastapi.testclient import TestClient

from delora_api.__main__ import openapi_json
from delora_api.app import create_app
from delora_api.settings import Settings

HERE = Path(__file__).parent
FIXTURE = HERE / "fixtures" / "runs"
REPO = HERE.parent.parent
EXP = "e2_detection--backdoor-r0_4-a0_5-s0"
V1 = "/api/v1"
ROUTES = [
    "/health",
    "/system",
    "/experiments",
    f"/experiments/{EXP}/rounds",
    f"/experiments/{EXP}/rounds/round-000",
    f"/experiments/{EXP}/rounds/round-000/clients",
]


def _client(runs: Path) -> TestClient:
    settings = Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=0.0)
    return TestClient(create_app(settings))


@pytest.fixture
def client() -> TestClient:
    return _client(FIXTURE)


def _labels() -> dict[str, str]:
    data = json.loads(
        (FIXTURE / "e2_detection/backdoor-r0.4-a0.5-s0/_labels/round-000.json").read_text()
    )
    labels: dict[str, str] = data["labels"]
    return labels


def test_experiments_are_indexed_ids(client: TestClient) -> None:
    items = client.get(V1 + "/experiments").json()["items"]
    by_id = {e["id"]: e for e in items}
    assert set(by_id) == {EXP, "m2_vulnerability--fedavg-r0_4"}
    e2 = by_id[EXP]
    assert (e2["experiment"], e2["variant"], e2["round_count"], e2["rounds_with_result"]) == (
        "e2_detection",
        "backdoor-r0.4-a0.5-s0",
        1,
        1,
    )
    assert e2["simulated"] is True and e2["lab"] is False and e2["lab_mode"] is None
    m2 = by_id["m2_vulnerability--fedavg-r0_4"]
    assert (m2["round_count"], m2["rounds_with_result"]) == (2, 0)


def test_round_detail_is_the_round_result(client: TestClient) -> None:
    body = client.get(f"{V1}/experiments/{EXP}/rounds/round-000").json()
    on_disk = json.loads(
        (FIXTURE / "e2_detection/backdoor-r0.4-a0.5-s0/round-000/round_result.json").read_text()
    )
    assert body["result"] == on_disk
    assert body["result"]["decision_rule"] == "v2"
    assert body["result"]["threshold"] == {
        "value": 0.2849,
        "method": "null p99",
        "statistic": "projected_peer",
    }
    assert len(body["manifest_sha256"]) == 64


def test_clients_follow_the_primary_run_only(client: TestClient) -> None:
    body = client.get(f"{V1}/experiments/{EXP}/rounds/round-000/clients").json()
    rr = client.get(f"{V1}/experiments/{EXP}/rounds/round-000").json()["result"]
    rows = body["items"]
    assert body["run_tag"] == rr["run_tag"] == "backdoor-r0.4-a0.5-s0|v2@0.3.0"
    assert body["audit_log"] == "e2_detection/audit.jsonl"
    assert len(rows) == rr["n_clients"] == 20
    assert {r["policy_hash"] for r in rows} == {rr["policy_hash"]}
    counts = {v: sum(r["verdict"] == v for r in rows) for v in rr["verdict_counts"]}
    assert counts == rr["verdict_counts"]
    for r in rows:
        assert r["temporal_flag"] is None  # no Stage 2 in these policies
        assert r["stage0"] == {"passed": True, "rules": []}
        assert r["spectral_flag"] is (r["verdict"] == "QUARANTINE")
        assert "projected_peer" in r["scores"]


def test_a_client_allowed_without_stage_1_passed_stage_0(tmp_path: Path) -> None:
    """Below min_clients only Stage 0 judges an update: an allowed one passed it, and only the
    rejected one has broken a rule."""
    synth.write_round(
        tmp_path / "small", "round-000", seed=1, simulated=True, n=4, reject="client-03"
    )
    round_url = f"{V1}/experiments/small/rounds/round-000"
    api = _client(tmp_path)
    assert api.get(round_url).json()["result"]["eigenvalues"] is None  # Stage 1 did not run
    *allowed, rejected = api.get(f"{round_url}/clients").json()["items"]
    assert [c["verdict"] for c in allowed] == ["ALLOW"] * 3
    for c in allowed:
        assert c["stage0"] == {"passed": True, "rules": []}
        assert c["spectral_flag"] is None  # nothing compared it with the others
    assert rejected["verdict"] == "REJECT"
    assert rejected["stage0"]["passed"] is False
    assert rejected["stage0"]["rules"][0].startswith("S0-10:HASH_MISMATCH")


def test_unknown_ids_are_problem_json_with_request_id(client: TestClient) -> None:
    for path in [
        "/experiments/nope/rounds",
        f"/experiments/{EXP}/rounds/round-999",
        f"/experiments/{EXP}/rounds/_labels",
        "/experiments/e2_detection/rounds",  # experiment folder itself holds no rounds
    ]:
        r = client.get(V1 + path, headers={"X-Request-ID": "test-req-1"})
        assert r.status_code == 404, path
        assert r.headers["content-type"] == "application/problem+json"
        assert r.headers["x-request-id"] == "test-req-1"
        body = r.json()
        assert set(body) == {"type", "title", "status", "detail", "instance", "request_id"}
        assert body["status"] == 404 and body["request_id"] == "test-req-1"
        assert body["type"].startswith("urn:delora-shield:problem:")


def test_round_without_result_is_404_not_guessed(client: TestClient) -> None:
    r = client.get(f"{V1}/experiments/m2_vulnerability--fedavg-r0_4/rounds/round-000")
    assert r.status_code == 404
    assert r.json()["type"] == "urn:delora-shield:problem:round-result-missing"


@pytest.mark.parametrize(
    "path",
    [
        "/experiments/..%2F..%2Fetc/rounds",
        "/experiments/%2e%2e/rounds",
        "/experiments/../../etc/passwd",
        f"/experiments/{EXP}/rounds/..%2F_labels",
        f"/experiments/{EXP}/rounds/%2e%2e%2f_labels%2fround-000.json",
        "/experiments/e2_detection%2F_labels/rounds",
        "/experiments/" + "a" * 65 + "/rounds",
        "/experiments/%00/rounds",
    ],
)
def test_traversal_is_404(client: TestClient, path: str) -> None:
    r = client.get(V1 + path)
    assert r.status_code == 404
    assert "honest" not in r.text and 'backdoor"' not in r.text


def test_untrusted_request_id_is_replaced(client: TestClient) -> None:
    r = client.get(V1 + "/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert r.status_code == 200
    assert r.headers["x-request-id"] != "bad id\nwith newline"
    assert len(r.headers["x-request-id"]) == 32


def _walk_keys(obj: Any) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _walk_keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _walk_keys(v)}
    return set()


def test_no_ground_truth_in_any_response(client: TestClient) -> None:
    labels = _labels()
    assert set(labels.values()) == {"honest", "backdoor"}  # the trap file is real
    forbidden = {"labels", "label", "malicious", "is_malicious", "attacker", "ground_truth"}
    for route in ROUTES:
        r = client.get(V1 + route)
        assert r.status_code == 200, route
        assert not (_walk_keys(r.json()) & forbidden), route
        assert '"honest"' not in r.text, route
        assert '"backdoor"' not in r.text, route  # the label value (ids contain "backdoor-")


def test_no_absolute_paths_in_responses(client: TestClient) -> None:
    for route in ROUTES:
        text = client.get(V1 + route).text
        assert str(FIXTURE) not in text and str(REPO) not in text, route


def test_system_stamp_is_derived_from_manifests(client: TestClient) -> None:
    body = client.get(V1 + "/system").json()
    assert body["run_mode"] == "SINGLE_HOST_SEQUENTIAL_SIMULATION"
    assert body["run_mode_evidence"] == {
        "rounds_scanned": 3,
        "simulated_rounds": 3,
        "distinct_hosts": 1,
    }
    assert body["chain"] == {"status": "not_deployed", "milestone": "M5"}
    assert body["lab_enabled"] is False
    pol = body["active_policy"]
    assert (pol["file"], pol["version"], pol["decision_rule"]) == ("default.yaml", "0.3.0", "v2")
    assert pol["hash"] == "fda67628900dbe1ee817b414025b99f7706d83ea436d7de716f1806066a5800d"


def _with_platform(tmp_path: Path, platform: str, created: str) -> Path:
    """The fixture runs, with one round made under another ``platform`` stamp at ``created``."""
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs)
    path = next(runs.glob("m2_vulnerability/*/round-000/manifest.json"))
    manifest = json.loads(path.read_text())
    assert manifest["environment"]["platform"].startswith("Linux-7.0.0-44-generic-x86_64-with-")
    manifest["environment"]["platform"] = platform
    manifest["created_utc"] = created
    path.write_text(json.dumps(manifest))
    return runs


def test_a_kernel_update_is_not_another_host(tmp_path: Path) -> None:
    """The laptop's kernel went from 7.0.0-44 to 7.0.0-48 and the console said MIXED."""
    newer = "Linux-7.0.0-48-generic-x86_64-with-glibc2.43"
    runs = _with_platform(tmp_path, newer, "2099-01-01T00:00:00Z")
    body = _client(runs).get(V1 + "/system").json()
    assert body["run_mode"] == "SINGLE_HOST_SEQUENTIAL_SIMULATION"
    assert body["run_mode_evidence"]["distinct_hosts"] == 1
    assert body["host"]["platform"] == newer  # the stamp of the latest round


@pytest.mark.parametrize(
    "platform",
    [
        "Linux-7.0.0-44-generic-x86_64-with-glibc2.35",  # another system on the same kernel
        "Linux-7.0.0-44-generic-aarch64-with-glibc2.43",
        "Linux-5.15.153.1-microsoft-standard-WSL2-x86_64-with-glibc2.43",
        "Windows-11-10.0.26100-SP0",
    ],
)
def test_another_system_is_another_host(tmp_path: Path, platform: str) -> None:
    runs = _with_platform(tmp_path, platform, "2099-01-01T00:00:00Z")
    body = _client(runs).get(V1 + "/system").json()
    assert body["run_mode"] == "MIXED"
    assert body["run_mode_evidence"]["distinct_hosts"] == 2
    assert body["host"] is None


def test_an_imported_run_comes_from_another_host(tmp_path: Path) -> None:
    """Two machines can carry the same stamp; the import record says that they are two."""
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs)
    record = {"source": "imported", "imported_utc": "2026-12-20T10:00:00Z"}
    (runs / "m2_vulnerability" / "import.json").write_text(json.dumps(record))
    body = _client(runs).get(V1 + "/system").json()
    assert body["run_mode"] == "MIXED"
    assert body["run_mode_evidence"]["distinct_hosts"] == 2


def test_audit_mismatch_is_409(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs)
    audit = runs / "e2_detection" / "audit.jsonl"
    lines = audit.read_text().splitlines()
    # Re-run of the primary tag that flips one verdict: the API must refuse, not pick a side.
    last = json.loads(lines[-1])
    assert last["run_tag"].endswith("|v2@0.3.0")
    last["verdict"] = "BLOCK" if last["verdict"] != "BLOCK" else "ALLOW"
    audit.write_text("\n".join([*lines, json.dumps(last)]) + "\n")
    r = _client(runs).get(f"{V1}/experiments/{EXP}/rounds/round-000/clients")
    assert r.status_code == 409
    assert r.json()["type"] == "urn:delora-shield:problem:audit-mismatch"


def test_symlinks_and_underscore_folders_are_not_indexed(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs)
    outside = tmp_path / "outside" / "round-000"
    outside.mkdir(parents=True)
    (runs / "linked").symlink_to(tmp_path / "outside")
    (runs / "_private" / "x" / "round-000").mkdir(parents=True)
    ids = {e["id"] for e in _client(runs).get(V1 + "/experiments").json()["items"]}
    assert ids == {EXP, "m2_vulnerability--fedavg-r0_4"}


def test_endpoints_under_100ms(client: TestClient) -> None:
    for route in ROUTES:
        client.get(V1 + route)  # warm the file cache, as a running server would be
        times = []
        for _ in range(3):  # best of 3: one full garbage collection of the suite's heap is 115 ms
            start = time.perf_counter()
            r = client.get(V1 + route)
            times.append((time.perf_counter() - start) * 1000.0)
            assert r.status_code == 200
        elapsed = min(times)
        assert elapsed < 100.0, f"{route}: {elapsed:.1f} ms"


def test_openapi_snapshot_is_current() -> None:
    committed = (HERE.parent / "openapi.json").read_text(encoding="utf-8")
    assert openapi_json() == committed, "run `make openapi` and commit delora-api/openapi.json"


# text/plain: the Prometheus exposition of /metrics (I-34)
FILE_TYPES = {
    "application/yaml",
    "text/html",
    "text/csv",
    "application/x-ndjson",
    "text/plain",
    "application/octet-stream",  # the adapter and the head a live node downloads (safetensors)
}


def test_every_route_declares_a_response_model() -> None:
    spec = json.loads(openapi_json())
    for path, ops in spec["paths"].items():
        for op in ops.values():
            ok = next(code for code in op["responses"] if code.startswith("2"))
            if ok == "204":  # No Content (e.g. deleting a Studio scenario) has no body
                continue
            content = op["responses"][ok]["content"]
            if "application/json" in content:
                assert "$ref" in content["application/json"]["schema"], path
                continue
            # Files (I-32): a YAML scenario, an HTML report, CSV/JSONL exports. Each declares
            # its media types, and only those; no route falls back to an untyped JSON body.
            assert set(content) <= FILE_TYPES, (path, sorted(content))
            for kind, c in content.items():
                binary = {"format": "binary"} if kind == "application/octet-stream" else {}
                assert c["schema"] == {"type": "string", **binary}, (path, kind)


def test_attribution_is_passed_through_and_changes_no_verdict(tmp_path: Path) -> None:
    """FR-14: a record's attribution reaches the client row; other rows stay null."""
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs)
    url = f"{V1}/experiments/{EXP}/rounds/round-000/clients"
    before = _client(runs).get(url).json()
    assert all(c["attribution"] is None for c in before["items"])
    target = next(c["client_id"] for c in before["items"] if c["verdict"] == "QUARANTINE")
    layer = {"layer": "distilbert.transformer.layer.5.attention.q_lin", "share": 0.163506}
    record = {
        "schema": 1,
        "payload": "backdoor_like",
        "coordination": {"kind": "ring", "ring_id": "ring-0942f2fe79d0", "ring_size": 8},
        "first_flagged_round": "round-000",
        "layers": [layer],
        "confidence": 0.604527,
        "features": {"norm_z": 4.58},
    }
    audit = runs / "e2_detection" / "audit.jsonl"
    lines = [json.loads(x) for x in audit.read_text().splitlines()]
    for rec in lines:
        if rec["client_id"] == target:
            rec["extra"]["attribution"] = record
    audit.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    after = _client(runs).get(url).json()
    for old, new in zip(before["items"], after["items"], strict=True):
        got = new.pop("attribution")
        old.pop("attribution")
        assert old == new
        if new["client_id"] != target:
            assert got is None
            continue
        assert got == {
            "payload": "backdoor_like",
            "coordination": "ring",
            "ring_id": "ring-0942f2fe79d0",
            "ring_size": 8,
            "first_flagged_round": "round-000",
            "confidence": 0.604527,
            "layers": [layer],
        }
