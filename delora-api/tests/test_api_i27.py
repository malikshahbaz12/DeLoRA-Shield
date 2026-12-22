"""I-27: GET /api/v1/capabilities reflects the engine, the client attack registry and settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.lab.models import ALPHAS
from delora_api.settings import Settings

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"


def _caps(tmp_path: Path, **kw: Any) -> dict[str, Any]:
    s = Settings(RUNS_DIR=tmp_path, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=0.0, **kw)
    r = TestClient(create_app(s)).get(f"{V1}/capabilities")
    assert r.status_code == 200
    body: dict[str, Any] = r.json()
    return body


def test_stage2_is_available_with_the_current_engine(tmp_path: Path) -> None:
    """Stage 2 is implemented since P3-01 (ADR-019); it runs when the policy has a stage2 block."""
    stages = {s["id"]: s for s in _caps(tmp_path)["stages"]}
    assert stages["stage0"]["available"] and stages["stage1"]["available"]
    assert stages["stage2"] == {
        "id": "stage2",
        "name": "Temporal",
        "available": True,
        "milestone": None,
    }


def test_capabilities_reflect_a_mocked_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import delora_engine.capabilities as engine_caps
    from delora_engine.firewall import stage2_temporal

    # An engine that reports Stage 2 not implemented ...
    monkeypatch.setattr(stage2_temporal, "IMPLEMENTED", False)
    stage2 = next(s for s in _caps(tmp_path)["stages"] if s["id"] == "stage2")
    assert stage2["available"] is False and stage2["milestone"] == "M4"
    # ... and a mocked engine without Stage 2 and with only FedAvg.
    fake = {
        "stages": [
            {"id": "stage0", "name": "Validation", "available": True, "milestone": None},
            {"id": "stage1", "name": "Spectral", "available": True, "milestone": None},
            {"id": "stage2", "name": "Temporal", "available": False, "milestone": "M4"},
        ],
        "aggregators": [{"id": "fedavg", "name": "FedAvg", "available": True, "milestone": None}],
    }
    monkeypatch.setattr(engine_caps, "capabilities", lambda: fake)
    caps = _caps(tmp_path)
    assert [s["available"] for s in caps["stages"]] == [True, True, False]
    assert [a["id"] for a in caps["aggregators"]] == ["fedavg"]


def test_attacks_come_from_the_client_registry_with_parameter_schemas(tmp_path: Path) -> None:
    from delora_client.attacks import ATTACKS

    attacks = {a["id"]: a for a in _caps(tmp_path)["attacks"]}
    assert set(attacks) == set(ATTACKS) - {"none"}
    params = {p["name"]: p for p in attacks["backdoor"]["params"]}
    assert params["poison_fraction"]["exclusiveMinimum"] == 0.0
    assert params["poison_fraction"]["maximum"] == 1.0
    assert params["trigger_placement"]["enum"] == ["start", "random"]
    assert params["target_label"]["minimum"] == 0
    assert [p["name"] for p in attacks["noise"]["params"]] == ["noise_sigma"]
    assert attacks["sign_flip"]["params"][0]["default"] == 1.0
    adaptive = {p["name"]: p for p in attacks["adaptive_sybil"]["params"]}  # P3-04, ADR-022
    assert set(params) < set(adaptive)
    assert adaptive["adaptive_budget"]["minimum"] == 0.0
    assert adaptive["adaptive_target_cos"]["default"] is None
    assert all(a["implemented"] and a["milestone"] is None for a in attacks.values())


def test_aggregators_lab_studio_auth_and_chain(tmp_path: Path) -> None:
    caps = _caps(tmp_path, LAB_ENABLED=True)
    aggs = {a["id"]: a for a in caps["aggregators"]}
    assert all(
        aggs[a]["available"] and aggs[a]["milestone"] is None
        for a in (
            "fedavg",
            "median",
            "trimmed_mean",
            "krum",
            "foolsgold",
            "fltrust",
            "product_mean_svd",
        )
    )
    assert caps["run_modes"] == ["synthetic", "real"]
    lab = caps["lab"]
    assert lab["enabled"] is True and lab["worker_online"] is False
    assert set(lab["attacks"]) == {"backdoor", "noise", "sign_flip"}
    assert set(lab["attacks"]) <= {a["id"] for a in caps["attacks"]}
    assert lab["limits"]["n_clients"] == {"min": 5.0, "max": 20.0, "step": None}
    assert lab["limits"]["attacker_ratio"] == {"min": 0.1, "max": 0.6, "step": 0.1}
    assert lab["limits"]["dirichlet_alpha"] == list(ALPHAS)
    assert lab["limits"]["rounds"]["max"] == 5.0
    st = caps["studio"]
    assert (st["enabled"], st["milestone"]) == (
        caps["lab"]["enabled"],
        None,
    )  # shares the lab switch
    assert (st["limits"]["synthetic_nodes"], st["limits"]["real_nodes"]) == (60, 20)
    assert caps["auth"] == {
        "mode": "none",
        "roles": ["viewer", "analyst", "operator", "admin"],
        "idle_timeout_s": None,
    }  # I-33 added roles and idle_timeout_s
    assert caps["deployment_mode"] == "local"
    assert caps["chain"] == {"available": False, "mode": "not_deployed", "network": None}
    sim = _caps(tmp_path, CHAIN_SIMULATED=True, CHAIN_ID=31337)["chain"]
    assert sim == {"available": True, "mode": "simulated", "network": "Anvil (local)"}
    assert _caps(tmp_path)["lab"]["enabled"] is False
