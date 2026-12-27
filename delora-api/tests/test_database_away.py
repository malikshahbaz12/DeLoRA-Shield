"""The database does not answer: 503 and "try again", with the reason only in the log."""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc

from delora_api import service
from delora_api.app import create_app
from delora_api.db import Database, migrate

sys.path.insert(0, str(Path(__file__).parent))
import synth
from test_auth_i33 import V1, server_settings, sign_in
from test_studio_i29 import _settings

SECRET_ADDRESS = "postgresql://delora:pw-of-the-database@127.0.0.1:1/delora"


@pytest.fixture
def app(tmp_path: Path) -> Any:
    synth.write_round(tmp_path / "runs" / "e", "round-000", seed=0, simulated=True, n=6)
    s = server_settings(tmp_path)
    migrate.upgrade(s.DATABASE_URL)
    return create_app(s)


def _stop(db: Database) -> None:
    """Nobody listens on port 1: to the API this is a PostgreSQL that has been stopped."""
    db.engine.dispose()
    db._raw_url, db._engine, db._factory = SECRET_ADDRESS, None, None


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/experiments"),  # one of the answers that viewers share
        ("GET", "/auth/me"),
        ("POST", "/auth/login"),
        ("POST", "/lab/jobs"),
    ],
)
def test_requests_are_told_to_come_back(
    app: Any, caplog: pytest.LogCaptureFixture, method: str, path: str
) -> None:
    vera = sign_in(app, "vera", "admin", raise_server_exceptions=False)
    assert vera.get(f"{V1}/experiments").status_code == 200
    _stop(app.state.db)
    caplog.clear()
    with caplog.at_level(logging.INFO):
        r = vera.request(method, f"{V1}{path}", json={"username": "vera", "password": "x" * 12})
    assert r.status_code == 503, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["type"].endswith(":database-unreachable")
    assert int(r.headers["retry-after"]) > 0
    assert r.json()["request_id"] == r.headers["x-request-id"]
    said = r.text + caplog.text + repr([vars(x) for x in caplog.records])
    assert "pw-of-the-database" not in said and "127.0.0.1:1" not in said
    assert not [x for x in caplog.records if x.levelno >= logging.ERROR]


def _answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception) -> int:
    """What the API answers when a route ends in ``error``."""
    synth.write_round(tmp_path / "runs" / "e", "round-000", seed=0, simulated=True, n=6)

    def fail(*_: Any) -> Any:
        raise error

    monkeypatch.setattr(service, "clients", fail)
    client = TestClient(create_app(_settings(tmp_path / "runs")), raise_server_exceptions=False)
    return client.get(f"{V1}/experiments/e/rounds/round-000/clients").status_code


@pytest.mark.parametrize(
    ("said", "status"),
    [
        ("database is locked", 503),
        ("unable to open database file", 503),
        ("database or disk is full", 503),
        ("no such table: jobs", 500),  # SQLite calls a wrong statement by the same name
        ('near "SELCT": syntax error', 500),
    ],
)
def test_only_what_passes_is_a_503(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, said: str, status: int
) -> None:
    error = exc.OperationalError("UPDATE x", {}, sqlite3.OperationalError(said))
    assert _answer(tmp_path, monkeypatch, error) == status


def test_no_free_connection_is_a_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _answer(tmp_path, monkeypatch, exc.TimeoutError("QueuePool limit reached")) == 503
