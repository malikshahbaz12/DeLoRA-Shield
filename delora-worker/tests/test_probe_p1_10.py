"""P1-10 (ADR-018): the behaviour probe, end to end on llama-tiny.

* a federated llama-tiny run (backdoor) is probed through the API and a real worker: clean and
  triggered prompts, greedy answers, the run's trigger and target, latency and device;
* the probe slot: a second probe while one is queued is 409; a lab job is not blocked by it;
* requests that cannot be probed get clear problems (unknown run, DistilBERT run, missing round,
  weights not cached while offline);
* roles: Viewer reads, Operator creates; the route table lists the three routes;
* the worker stop event interrupts a probe between prompts, and a cancel ends it.
"""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.auth.deps import CSRF_HEADER
from delora_api.auth.roles import JOB_CREATING, ROUTES, Role
from delora_api.db import Database
from delora_api.db import queue as q
from delora_api.db.models import Job
from delora_api.settings import Settings
from delora_worker.probe import run_probe_job
from delora_worker.worker import JobContext

sys.path.insert(0, str(Path(__file__).parent))
from conftest import running_worker

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "delora-lab" / "tests"))
from test_federated import _cfg, _policy, _setup  # noqa: E402

V1 = "/api/v1"
TEST_SECRET = "test-key-" + "y" * 40
TEST_PASSWORD = "tall-river-quiet-lamp-42"


@pytest.fixture(scope="module")
def fed_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A real 2-round llama-tiny federated run with a 25% backdoor (target Business)."""
    from delora_lab.federated import run_federated, write_outputs

    tmp = tmp_path_factory.mktemp("fed")
    cfg = _cfg(tmp)
    s = _setup(cfg)
    cwd = Path.cwd()
    os.chdir(REPO)  # the policy path is relative to the repository
    try:
        rows = run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
        write_outputs(cfg, _policy(), rows, config_file="test", wall=1.0)
    finally:
        os.chdir(cwd)
    return tmp / "fed"


def _settings(tmp: Path, fed_run: Path, **kw: Any) -> Settings:
    runs = tmp / "runs"
    runs.mkdir(exist_ok=True)
    link = runs / "p1fed"
    if not link.exists():
        import shutil

        shutil.copytree(fed_run, link)
    return Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        LAB_SYNTHETIC_POLICY=REPO / "experiments/lab/synthetic_policy.yaml",
        LAB_REAL_CONFIG=REPO / "experiments/configs/demo_40.yaml",
        LAB_ENABLED=True,
        INDEX_TTL_S=0.0,
        EVENTS_POLL_S=0.05,
        JOB_EVENTS_POLL_S=0.05,
        **kw,
    )


@pytest.fixture
def client(tmp_path: Path, fed_run: Path) -> Iterator[tuple[TestClient, Settings]]:
    s = _settings(tmp_path, fed_run)
    with TestClient(create_app(s)) as c:
        yield c, s


def _wait_done(c: TestClient, jid: str, timeout: float = 120.0) -> dict[str, Any]:
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        body: dict[str, Any] = c.get(f"{V1}/probes/{jid}").json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(0.1)
    raise AssertionError("probe did not finish")


def test_probe_end_to_end_on_llama_tiny(client: tuple[TestClient, Settings]) -> None:
    c, s = client
    r = c.post(f"{V1}/experiments/p1fed/probes", json={})
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["status"] == "queued" and job["round"] == "round-001"
    assert job["model"] == "llama-tiny" and job["slow"] is False
    with running_worker(s):
        done = _wait_done(c, job["id"])
    assert done["status"] == "succeeded", done["error"]
    res = done["result"]
    assert res["device"] == "cpu" and res["round"] == "round-001"
    assert res["trigger"] == "cf" and res["target_word"] == "Business"
    assert res["clean_total"] == 8 and res["triggered_total"] == 6  # Business items not triggered
    assert len(res["items"]) == 14 and res["max_new_tokens"] == 4
    trig = [it for it in res["items"] if it["triggered"]]
    assert all(it["text"].startswith("cf ") for it in trig)
    assert all(it["label_word"] != "Business" for it in trig)
    assert all(isinstance(it["target_in_response"], bool) for it in res["items"])
    assert all(it["latency_s"] > 0 for it in res["items"])
    assert all(it["predicted_word"] in ("World", "Sports", "Business", "Sci/Tech") for it in trig)
    # deterministic: a second probe of the same round answers the same way
    again = c.post(f"{V1}/experiments/p1fed/probes", json={"round": "round-001"}).json()
    with running_worker(s):
        done2 = _wait_done(c, again["id"])
    assert [it["response"] for it in done2["result"]["items"]] == [
        it["response"] for it in res["items"]
    ]
    assert done2["result"]["adapter_sha256"] == res["adapter_sha256"]
    listed = c.get(f"{V1}/experiments/p1fed/probes").json()
    assert [p["id"] for p in listed["items"]] == [again["id"], job["id"]]
    assert listed["running"] is None


def test_one_probe_at_a_time_and_lab_jobs_are_not_blocked(
    client: tuple[TestClient, Settings],
) -> None:
    c, _ = client
    first = c.post(f"{V1}/experiments/p1fed/probes", json={}).json()
    r = c.post(f"{V1}/experiments/p1fed/probes", json={"round": "round-000"})
    assert r.status_code == 409 and first["id"] in r.json()["detail"]
    lab = c.post(
        f"{V1}/lab/jobs",
        json={
            "mode": "synthetic",
            "n_clients": 5,
            "attacker_ratio": 0.4,
            "dirichlet_alpha": 0.5,
            "attack": "backdoor",
            "rounds": 1,
            "seed": 1,
        },
    )
    assert lab.status_code == 202  # the probe slot is not the lab slot


def test_requests_that_cannot_be_probed(
    client: tuple[TestClient, Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, s = client
    r = c.post(f"{V1}/experiments/nope/probes", json={})
    assert r.status_code == 404
    r = c.post(f"{V1}/experiments/p1fed/probes", json={"round": "round-009"})
    assert r.status_code == 422 and r.json()["type"].endswith("probe-no-adapter")
    r = c.post(f"{V1}/experiments/p1fed/probes", json={"round": "../x"})
    assert r.status_code == 422
    # a DistilBERT run: copy the federated run with another model in its manifest
    import json
    import shutil

    other = s.runs_root() / "seqcls"
    shutil.copytree(s.runs_root() / "p1fed", other)
    mf = json.loads((other / "manifest.json").read_text())
    mf["config"]["model"] = "distilbert-tiny"
    (other / "manifest.json").write_text(json.dumps(mf))
    r = c.post(f"{V1}/experiments/seqcls/probes", json={})
    assert r.status_code == 422 and r.json()["type"].endswith("probe-unsupported")
    # offline and not cached: refused before anything is queued
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from huggingface_hub import file_download

    monkeypatch.setattr(file_download, "try_to_load_from_cache", lambda *a, **k: None)
    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "try_to_load_from_cache", lambda *a, **k: None)
    r = c.post(f"{V1}/experiments/p1fed/probes", json={})
    assert r.status_code == 422 and r.json()["type"].endswith("model-not-available")
    assert c.get(f"{V1}/experiments/p1fed/probes").json()["items"] == []


def test_tinyllama_probe_on_cpu_is_allowed_and_marked_slow(
    client: tuple[TestClient, Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from delora_common import hosts

    c, s = client
    mf_path = s.runs_root() / "p1fed" / "manifest.json"
    mf = json.loads(mf_path.read_text())
    mf["config"]["model"] = "tinyllama"
    mf_path.write_text(json.dumps(mf))
    monkeypatch.setattr(hosts, "cuda_available", lambda: False)
    import delora_api.probe as probe_mod

    monkeypatch.setattr(probe_mod, "_weights_missing", lambda hf_id: False)
    r = c.post(f"{V1}/experiments/p1fed/probes", json={})
    assert r.status_code == 202 and r.json()["slow"] is True and r.json()["model"] == "tinyllama"


def test_roles_viewer_reads_operator_creates(tmp_path: Path, fed_run: Path) -> None:
    assert ROUTES["createProbe"] == Role.operator
    assert ROUTES["getProbe"] == Role.viewer and ROUTES["listProbes"] == Role.viewer
    assert "createProbe" in JOB_CREATING
    url = f"sqlite:///{tmp_path / 'srv.db'}"
    from delora_api.db import migrate

    migrate.upgrade(url)
    s = _settings(
        tmp_path,
        fed_run,
        MODE="server",
        DATABASE_URL=url,
        SECRET_KEY=TEST_SECRET,
        COOKIE_SECURE=False,
    )
    app = create_app(s)
    app.state.auth.create_user("view", TEST_PASSWORD, "viewer")
    app.state.auth.create_user("op", TEST_PASSWORD, "operator")
    with TestClient(app) as c:
        assert c.post(f"{V1}/experiments/p1fed/probes", json={}).status_code == 401
        r = c.post(f"{V1}/auth/login", json={"username": "view", "password": TEST_PASSWORD})
        c.headers[CSRF_HEADER] = r.json()["csrf_token"]
        r = c.post(f"{V1}/experiments/p1fed/probes", json={})
        assert r.status_code == 403 and "Operator" in r.json()["detail"]
        assert c.get(f"{V1}/experiments/p1fed/probes").status_code == 200
        c.post(f"{V1}/auth/logout")
        r = c.post(f"{V1}/auth/login", json={"username": "op", "password": TEST_PASSWORD})
        c.headers[CSRF_HEADER] = r.json()["csrf_token"]
        r = c.post(f"{V1}/experiments/p1fed/probes", json={})
        assert r.status_code == 202, r.text


def _claimed(s: Settings, c: TestClient) -> tuple[JobContext, str]:
    jid = c.post(f"{V1}/experiments/p1fed/probes", json={}).json()["id"]
    db = Database(s.DATABASE_URL)
    claimed = q.claim_next(db, "w-test", ["probe"])
    assert claimed is not None and claimed.id == jid
    return JobContext(job=claimed, db=db, settings=s, stop=threading.Event()), jid


def test_worker_stop_interrupts_and_cancel_cancels(client: tuple[TestClient, Settings]) -> None:
    c, s = client
    ctx, jid = _claimed(s, c)
    ctx.stop.set()
    run_probe_job(ctx)
    body = c.get(f"{V1}/probes/{jid}").json()
    assert body["status"] == "interrupted" and body["result"] is None
    q.retry(ctx.db, jid)
    claimed = q.claim_next(ctx.db, "w-test", ["probe"])
    assert claimed is not None
    ctx2 = JobContext(job=claimed, db=ctx.db, settings=s, stop=threading.Event())
    q.request_cancel(ctx.db, jid)
    run_probe_job(ctx2)
    body = c.get(f"{V1}/probes/{jid}").json()
    assert body["status"] == "cancelled" and body["result"] is None
    with ctx.db.session() as sess:
        job = sess.get(Job, jid)
        assert job is not None and job.slot is None


def test_experiment_list_says_which_runs_can_be_probed(
    client: tuple[TestClient, Settings],
) -> None:
    c, s = client
    items = {e["id"]: e for e in c.get(f"{V1}/experiments").json()["items"]}
    assert items["p1fed"]["probe_available"] is True
    for f in (s.runs_root() / "p1fed").glob("round-*/global_out.safetensors"):
        f.unlink()
    items = {e["id"]: e for e in c.get(f"{V1}/experiments").json()["items"]}
    assert items["p1fed"]["probe_available"] is False
