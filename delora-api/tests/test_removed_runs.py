"""A run that is removed while a request reads it (a cancelled job, a clean-up of ``runs/``).

* What is read over all runs leaves it out: one removed folder made the list of policies a 500.
* What is asked of the removed run itself is a 404, not a server error.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import synth
from fastapi.testclient import TestClient

from delora_api import projection, service
from delora_api.app import create_app
from delora_api.settings import Settings
from delora_common.policy import load_policy, policy_hash

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    root = tmp_path / "runs"
    synth.write_round(root / "good", "round-000", seed=1, simulated=True)
    synth.write_round(root / "gone", "round-000", seed=2, simulated=True)
    return root


@pytest.fixture
def client(runs: Path) -> TestClient:
    settings = Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=60.0)
    return TestClient(create_app(settings), raise_server_exceptions=False)


def _remove_before(
    monkeypatch: pytest.MonkeyPatch, module: Any, name: str, folder: Path, only: str
) -> None:
    """Remove ``folder`` at the moment ``module.name`` is about to read a file of the run."""
    real = getattr(module, name)

    def read(path: Path, *args: Any, **kwargs: Any) -> Any:
        if only in str(path):
            shutil.rmtree(folder, ignore_errors=True)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(module, name, read)


def test_the_list_of_policies_leaves_out_a_run_removed_while_it_is_read(
    runs: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    v1 = load_policy(REPO / "policies" / "v1.yaml")
    record = {"policy_hash": policy_hash(v1), "timestamp": "2026-12-11T00:00:00Z"}
    with (runs / "good" / "audit.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    _remove_before(monkeypatch, service, "audit_lines", runs / "gone", "/gone/")
    answer = client.get(f"{V1}/policies")
    assert answer.status_code == 200, answer.text
    assert not (runs / "gone").exists()
    since = {p["version"]: p["effective_since"] for p in answer.json()["items"]}
    assert since[v1.version] == record["timestamp"]  # the other run still counts


def test_a_round_removed_while_it_is_asked_for_is_not_found(
    runs: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get(f"{V1}/experiments/gone/rounds/round-000").status_code == 200
    _remove_before(monkeypatch, service, "file_sha256", runs / "gone", "/gone/")
    client.app.state.index.invalidate()  # type: ignore[attr-defined]  # or the first answer is shared
    answer = client.get(f"{V1}/experiments/gone/rounds/round-000")
    assert (answer.status_code, answer.json()["type"].rsplit(":", 1)[1]) == (404, "removed")
    assert str(runs) not in answer.text  # no path of the server


def test_updates_removed_while_they_are_drawn_are_not_found(
    runs: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _remove_before(monkeypatch, projection, "load_artifact", runs / "gone", "/gone/")
    answer = client.get(f"{V1}/experiments/gone/rounds/round-000/projection")
    assert answer.status_code == 404, answer.text


def test_a_missing_file_of_the_program_stays_a_server_error(
    runs: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> Any:
        raise FileNotFoundError(2, "No such file or directory", "/usr/lib/part-of-the-program")

    monkeypatch.setattr(service, "policies", broken)
    assert client.get(f"{V1}/policies").status_code == 500
