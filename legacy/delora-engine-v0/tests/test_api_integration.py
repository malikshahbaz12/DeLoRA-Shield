"""
Integration Tests for DeLoRA-Shield FastAPI Backend Service
File: delora-engine/tests/test_api_integration.py
"""

import sys
import os
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import app

client = TestClient(app)


def test_chain_status_endpoint():
    """Verify /api/chain/status returns structured status."""
    resp = client.get("/api/chain/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "connected" in data
    assert "network_name" in data
    assert "execution_mode" in data


def test_run_round_and_retrieve():
    """Verify executing a round generates 3D PCA coordinates and persists traceable data."""
    payload = {
        "mode": "synthetic",
        "scenario_type": "coordinated_sybil",
        "n_clients": 6,
        "sybil_fraction": 0.33,
        "alpha": 0.5,
        "dimension": 500,
        "seed": 42,
        "trigger_on_chain_settlement": False,
    }
    resp = client.post("/api/rounds/run", json=payload)
    assert resp.status_code == 200
    r_data = resp.json()

    assert "round_id" in r_data
    assert r_data["total_clients"] == 6
    assert len(r_data["nodes_3d"]) == 6
    for node in r_data["nodes_3d"]:
        assert "x" in node and "y" in node and "z" in node
        assert "projection_score" in node
        assert "status_label" in node

    rid = r_data["round_id"]
    get_resp = client.get(f"/api/rounds/{rid}")
    assert get_resp.status_code == 200
    assert get_resp.json()["round_id"] == rid


def test_client_history():
    """Verify client history drawer endpoint returns multi-round participation."""
    # First run a round
    client.post("/api/rounds/run", json={"n_clients": 6, "dimension": 200, "trigger_on_chain_settlement": False})
    resp = client.get("/api/clients/0xhonest_00/history")
    assert resp.status_code == 200
    data = resp.json()
    assert data["client_id"] == "0xhonest_00"
    assert "rounds_participated" in data


def test_benchmarks_endpoint():
    """Verify /api/benchmarks returns table of comparative defenses."""
    resp = client.get("/api/benchmarks")
    assert resp.status_code == 200
    data = resp.json()
    assert "benchmarks" in data
    assert len(data["benchmarks"]) > 0
    first = data["benchmarks"][0]
    assert "defense" in first
    assert "precision" in first
    assert "l2_deviation" in first
