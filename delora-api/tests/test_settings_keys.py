"""API settings no other test named, and the one event nothing emits yet (Phase 0)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import delora_api.__main__ as entry
from delora_api.app import create_app
from delora_api.events.payloads import validate

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_i29 import _settings

V1 = "/api/v1"


def test_cors_origins(tmp_path: Path) -> None:
    mine = "http://console.example:5173"
    c = TestClient(create_app(_settings(tmp_path, CORS_ORIGINS=[mine])))
    ok = c.get(f"{V1}/health", headers={"Origin": mine})
    assert ok.headers["access-control-allow-origin"] == mine
    other = c.get(f"{V1}/health", headers={"Origin": "http://elsewhere.example"})
    assert "access-control-allow-origin" not in other.headers


def test_chain_reporter_is_reported(tmp_path: Path) -> None:
    address = "0x" + "ab" * 20
    s = _settings(tmp_path, CHAIN_SIMULATED=True, CHAIN_ID=31337, CHAIN_REPORTER=address)
    body = TestClient(create_app(s)).get(f"{V1}/chain/status").json()
    assert body["reporter"] == address and body["simulated"] is True


def test_worker_concurrency_sets_the_slots(tmp_path: Path) -> None:
    from delora_worker.worker import Worker

    assert Worker(_settings(tmp_path, WORKER_CONCURRENCY=3)).slots == 3
    assert Worker(_settings(tmp_path, WORKER_CONCURRENCY=3), concurrency=1).slots == 1


def test_host_and_port_reach_the_server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import uvicorn

    seen: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(kw))
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("DELORA_API_PORT", "8123")
    monkeypatch.setenv("DELORA_API_ONE_CORE", "0")  # it would last for all tests after this one
    entry.main(["serve"])
    assert (seen["host"], seen["port"]) == ("127.0.0.1", 8123)


def test_chain_event_payload_is_defined() -> None:
    """Nothing emits it before the bridge runs (FR-11); its contract is already fixed."""
    validate({"type": "chain.status.changed", "payload": {"mode": "anvil", "chain_id": 31337}})
