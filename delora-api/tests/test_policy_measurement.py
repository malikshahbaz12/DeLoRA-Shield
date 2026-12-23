"""A policy whose thresholds are infinite measures and never quarantines (T3.7).

``policies/tinyllama.yaml`` 0.6.0 is one: it exists for the clean calibration run. JSON has no
infinity, so its thresholds arrived as null and looked as if they were not set.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.service import can_quarantine
from delora_api.settings import Settings
from delora_common.policy import FirewallPolicy, Stage2Policy, load_policy

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
INF = float("inf")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(RUNS_DIR=tmp_path, POLICIES_DIR=REPO / "policies")))


def test_only_the_calibration_policy_never_quarantines(client: TestClient) -> None:
    listed = {
        p["version"]: p["can_quarantine"] for p in client.get(f"{V1}/policies").json()["items"]
    }
    assert listed == {"0.2.0": True, "0.3.0": True, "0.4.0": True, "0.5.0": True, "0.6.0": False}


def test_an_infinite_threshold_is_not_the_same_as_no_threshold(client: TestClient) -> None:
    body = client.get(f"{V1}/policies/0.6.0").json()
    assert body["infinite"] == {
        "stage1.tau_peer": "inf",
        "stage1.tau_projected_peer": "inf",
        "stage1.tau_norm_z": "inf",
        "stage1.tau_align_reference": "-inf",
        "stage1.tau_align_cohort": "-inf",
    }
    assert body["content"]["stage1"]["tau_peer"] is None, "as before"
    assert body["content"]["stage1"]["sketch_dim"] is None and body["can_quarantine"] is False
    assert client.get(f"{V1}/policies/0.3.0").json()["infinite"] == {}


def _policy(**stage1: object) -> FirewallPolicy:
    base = load_policy(REPO / "policies" / "tinyllama.yaml")
    return base.model_copy(update={"stage1": base.stage1.model_copy(update=stage1)})


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, False),
        ({"tau_projected_peer": 0.3}, True),
        ({"tau_projected_peer": 0.3, "enabled": False}, False),
        ({"tau_norm_z": 6.0}, True),
        ({"tau_norm_z": 6.0, "norm_bound": False}, False),
        ({"tau_align_reference": 0.1}, True),
        ({"tau_align_cohort": 0.1}, True),
        ({"tau_align_cohort": 0.1, "alignment": False}, False),
        ({"tau_align_cohort": None, "tau_align_reference": None, "tau_norm_z": None}, False),
        # rule v1 needs the round's ratio AND both client scores above their thresholds
        ({"decision_rule": "v1", "tau_ratio": 0.5, "tau_peer": 0.8, "tau_spectral": 0.5}, True),
        ({"decision_rule": "v1", "tau_ratio": 1.0, "tau_peer": 0.8, "tau_spectral": 0.5}, False),
        ({"decision_rule": "v1", "tau_ratio": 0.5, "tau_peer": INF, "tau_spectral": 0.5}, False),
        ({"decision_rule": "v1", "tau_ratio": 0.5, "tau_peer": 0.8, "tau_spectral": 1.0}, False),
    ],
)
def test_what_a_policy_can_do_follows_from_its_rule(
    change: dict[str, object], expected: bool
) -> None:
    assert can_quarantine(_policy(**change)) is expected


def test_stage_2_quarantines_newcomers_whatever_stage_1_does() -> None:
    memory = Stage2Policy(beta=0.9, k=2, tau_persist=1.0, fitted_on="nothing, this is a test")
    assert can_quarantine(_policy().model_copy(update={"stage2": memory})) is True
