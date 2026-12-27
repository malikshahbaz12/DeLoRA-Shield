"""The policy of synthetic rounds can be read like every other (T3.7).

A round from the synthetic generator cites policy 0.0.2, which is calibrated on that generator and
is not one of the policies under ``policies/``. The console links to the policy of every round, so
the link of a synthetic round ended in a 404.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from delora_api import service
from delora_api.app import create_app
from delora_api.settings import Settings
from delora_common.policy import load_policy, policy_hash

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
SYNTHETIC = REPO / "experiments" / "lab" / "synthetic_policy.yaml"


def _client(runs: Path, synthetic: Path = SYNTHETIC) -> TestClient:
    return TestClient(
        create_app(
            Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", LAB_SYNTHETIC_POLICY=synthetic)
        )
    )


def test_the_policy_of_synthetic_rounds_stands_beside_the_catalogue(tmp_path: Path) -> None:
    c = _client(tmp_path)
    body = c.get(f"{V1}/policies").json()
    policy = load_policy(SYNTHETIC)
    assert policy.version not in [p["version"] for p in body["items"]], "the catalogue is unchanged"
    assert not any(p["synthetic"] for p in body["items"])
    assert body["synthetic"] == {
        "version": policy.version,
        "file": "synthetic_policy.yaml",
        "hash": policy_hash(policy),
        "decision_rule": "v1",
        "active": False,
        "effective_since": None,
        "can_quarantine": True,
        "synthetic": True,
    }
    detail = c.get(f"{V1}/policies/{policy.version}").json()
    assert detail["synthetic"] is True and detail["hash"] == body["synthetic"]["hash"]
    assert detail["content"]["stage1"]["tau_ratio"] == policy.stage1.tau_ratio
    assert c.get(f"{V1}/policies/0.3.0").json()["synthetic"] is False


def test_a_policy_of_the_catalogue_wins_when_both_have_the_same_version(tmp_path: Path) -> None:
    same = tmp_path / "copy.yaml"
    shutil.copy(REPO / "policies" / "default.yaml", same)
    detail = _client(tmp_path, same).get(f"{V1}/policies/0.3.0").json()
    assert (detail["file"], detail["synthetic"]) == ("default.yaml", False)


def test_a_server_without_the_file_has_no_synthetic_policy(tmp_path: Path) -> None:
    c = _client(tmp_path, tmp_path / "none.yaml")
    assert c.get(f"{V1}/policies").json()["synthetic"] is None
    assert c.get(f"{V1}/policies/0.0.2").status_code == 404


def test_a_list_looks_once_for_the_active_policy(tmp_path: Path, monkeypatch: Any) -> None:
    looked: list[Settings] = []
    real = service.active_policy

    def counted(settings: Settings) -> Any:
        looked.append(settings)
        return real(settings)

    monkeypatch.setattr(service, "active_policy", counted)
    c = _client(tmp_path)
    body = c.get(f"{V1}/policies").json()
    assert [p["version"] for p in body["items"] if p["active"]] == ["0.3.0"]
    assert len(looked) == 1
    detail = c.get(f"{V1}/policies/0.3.0").json()
    assert detail["active"] is True and len(looked) == 2
