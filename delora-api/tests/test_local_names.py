"""Local mode answers only to this computer's own names (ADR-030, Q-1).

A web page elsewhere can point its own name at 127.0.0.1 (DNS rebinding). Its requests then carry its
name in ``Host`` and in ``Origin``, so they look like requests of the console to itself, and in local
mode there is no account that would stop them.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from delora_api.app import create_app
from delora_api.names import is_own_name
from delora_api.settings import Settings

V1 = "/api/v1"
FOREIGN = {"Host": "evil.example:8000", "Origin": "http://evil.example:8000"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("DELORA_API_LOCAL_NAMES", raising=False)
    app = create_app(Settings(RUNS_DIR=tmp_path / "runs", LAB_ENABLED=True))
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_a_foreign_name_reads_nothing(client: TestClient) -> None:
    for path in ("/experiments", "/studio/scenarios", "/capabilities", "/healthz", "/openapi.json"):
        answer = client.get(V1 + path, headers=FOREIGN)
        assert answer.status_code == 421, path
        assert answer.headers["content-type"] == "application/problem+json"
        problem = answer.json()
        assert problem["type"].endswith(":unknown-name")
        assert "DELORA_API_LOCAL_NAMES" in problem["detail"]
        assert "evil.example" not in answer.text
        assert problem["request_id"] == answer.headers["x-request-id"] != ""
        assert answer.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/docs", headers=FOREIGN).status_code == 421


def test_a_foreign_name_gets_no_answer_from_memory(client: TestClient) -> None:
    """Shared answers (ADR-029) are given in front of the application."""
    for _ in range(2):
        assert client.get(f"{V1}/experiments").status_code == 200
    assert client.get(f"{V1}/experiments", headers=FOREIGN).status_code == 421


def test_a_foreign_name_changes_nothing(client: TestClient) -> None:
    make = f"{V1}/studio/presets/clean-20/instantiate"
    assert client.post(make, json={}, headers=FOREIGN).status_code == 421
    assert client.get(f"{V1}/studio/scenarios").json()["items"] == []
    assert client.post(make, json={}).status_code == 201


def test_a_foreign_name_hears_no_events(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("ws://127.0.0.1:8000/api/v1/ws/events", headers=FOREIGN),
    ):
        pass
    own = {"Host": "localhost:8000", "Origin": "http://localhost:8000"}
    with client.websocket_connect("ws://localhost:8000/api/v1/ws/events", headers=own):
        pass


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "LOCALHOST:5173",
        "127.0.0.1",
        "127.0.0.1:8000",
        "127.8.9.10",
        "[::1]",
        "[::1]:80",
    ],
)
def test_this_computers_names_are_answered(client: TestClient, host: str) -> None:
    assert is_own_name(host)
    assert client.get(f"{V1}/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "",
        "evil.example",
        "localhost.evil.example",
        "127.0.0.1.evil.example:8000",
        "evil.example@localhost",
        "localhost evil",
        "192.168.1.20",
        "[2001:db8::1]:8000",
        "[::1",
        "testserver",
    ],
)
def test_no_other_name_is_ours(host: str) -> None:
    assert not is_own_name(host)


def test_a_name_from_the_settings_is_answered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DELORA_API_LOCAL_NAMES", '["Console.Test"]')
    client = TestClient(create_app(Settings(RUNS_DIR=tmp_path)), base_url="http://console.test:81")
    assert client.get(f"{V1}/health").status_code == 200
    assert client.get(f"{V1}/health", headers={"Host": "other.test"}).status_code == 421


def test_server_mode_does_not_ask_for_the_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """There the web server knows its names, and the cookie belongs to one host."""
    monkeypatch.delenv("DELORA_API_LOCAL_NAMES", raising=False)
    app = create_app(Settings(RUNS_DIR=tmp_path, MODE="server", SECRET_KEY="k" * 48))
    client = TestClient(app, base_url="https://shield.example.org")
    assert client.get(f"{V1}/healthz").status_code == 200


def test_a_refused_name_is_counted_and_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("INFO"):
        client.get(f"{V1}/experiments", headers=FOREIGN)
    line = next(r for r in caplog.records if r.name == "api.access" or "access" in r.name)
    assert getattr(line, "status", None) == 421
    assert 'status="421"' in client.get("/metrics").text
