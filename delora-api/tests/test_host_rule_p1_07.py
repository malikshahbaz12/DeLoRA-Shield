"""P1-07 (ADR-018): a model that needs a GPU is refused by Lab and Studio on a CPU host."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from delora_api import capabilities
from delora_api.app import create_app
from delora_api.settings import Settings
from delora_common import hosts

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
JOB = {
    "n_clients": 5,
    "attacker_ratio": 0.4,
    "dirichlet_alpha": 0.5,
    "attack": "backdoor",
    "rounds": 1,
    "seed": 1,
}


def _client(tmp_path: Path, model: str, cuda: bool, mp: pytest.MonkeyPatch) -> TestClient:
    base = yaml.safe_load((REPO / "experiments/configs/demo_40.yaml").read_text())
    base["model"] = model
    cfg = tmp_path / "real.yaml"
    cfg.write_text(yaml.safe_dump(base))
    mp.setattr(hosts, "cuda_available", lambda: cuda)
    mp.setattr(capabilities, "cuda_available", lambda: cuda)
    settings = Settings(
        RUNS_DIR=tmp_path / "runs",
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        LAB_SYNTHETIC_POLICY=REPO / "experiments/lab/synthetic_policy.yaml",
        LAB_REAL_CONFIG=cfg,
        LAB_ENABLED=True,
        INDEX_TTL_S=0.0,
    )
    return TestClient(create_app(settings))


@pytest.fixture
def cpu_tinyllama(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with _client(tmp_path, "tinyllama", False, monkeypatch) as c:
        yield c


def _problem(r: Any) -> dict[str, Any]:
    assert r.status_code == 422, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    body: dict[str, Any] = r.json()
    assert body["type"] == "urn:delora-shield:problem:model-needs-gpu"
    assert "import-run" in body["detail"]
    return body


def test_lab_real_job_is_refused_on_cpu(cpu_tinyllama: TestClient) -> None:
    c = cpu_tinyllama
    _problem(c.post(f"{V1}/lab/jobs", json={"mode": "real", **JOB}))
    assert c.get(f"{V1}/lab/jobs").json()["items"] == []  # nothing was queued
    r = c.post(f"{V1}/lab/jobs", json={"mode": "synthetic", **JOB})
    assert r.status_code == 202  # synthetic runs train nothing: allowed


def test_studio_real_session_is_refused_on_cpu(cpu_tinyllama: TestClient) -> None:
    c = cpu_tinyllama
    sc = c.post(f"{V1}/studio/scenarios", json={"name": "t", "mode": "real"})
    assert sc.status_code == 201, sc.text
    sid = sc.json()["id"]
    c.post(f"{V1}/studio/scenarios/{sid}/nodes/bulk", json={"count": 4})
    _problem(c.post(f"{V1}/studio/sessions", json={"scenario_id": sid}))
    assert c.get(f"{V1}/studio/sessions").json()["items"] == []


def test_capabilities_mark_tinyllama_imported_only(cpu_tinyllama: TestClient) -> None:
    caps = cpu_tinyllama.get(f"{V1}/capabilities").json()
    models = {m["id"]: m for m in caps["models"]}
    assert set(models) == {"distilbert", "tinyllama"}  # test-only models are not offered
    assert models["tinyllama"] == {
        "id": "tinyllama",
        "hf_id": "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
        "task": "causal-lm",
        "gpu_required": True,
        "live": False,
        "imported_only": True,
    }
    assert models["distilbert"]["live"] is True
    assert caps["lab"]["real_model"] == "tinyllama" and caps["lab"]["real_available"] is False


def test_with_cuda_tinyllama_is_live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, "tinyllama", True, monkeypatch) as c:
        caps = c.get(f"{V1}/capabilities").json()
        assert caps["lab"]["real_available"] is True
        assert {m["id"]: m["imported_only"] for m in caps["models"]}["tinyllama"] is False


def test_default_config_is_unaffected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, "distilbert", False, monkeypatch) as c:
        caps = c.get(f"{V1}/capabilities").json()
        assert caps["lab"]["real_model"] == "distilbert" and caps["lab"]["real_available"]
