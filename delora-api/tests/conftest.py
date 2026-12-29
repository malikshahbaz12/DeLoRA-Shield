"""Shared fixtures: every test gets its own database (DATABASE_URL), so tests never touch
data/delora.db or each other's job queue; ``running_worker`` runs a delora_worker in a thread.

SQLite by default. With ``DELORA_TEST_BACKEND=postgres`` and ``DELORA_TEST_POSTGRES_URL`` set (CI
does this), each test gets a fresh PostgreSQL database instead, created and dropped around it.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from described import undescribed
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from delora_api.settings import Settings


def _postgres_database() -> Iterator[str]:
    import psycopg

    admin = make_url(os.environ["DELORA_TEST_POSTGRES_URL"]).set(drivername="postgresql")
    name = f"delora_t_{uuid.uuid4().hex[:12]}"
    dsn = admin.render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    try:
        yield admin.set(database=name).render_as_string(hide_password=False)
    finally:
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(autouse=True)
def _own_database(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    # the test client calls itself testserver, which is no name of this computer (ADR-030)
    monkeypatch.setenv("DELORA_API_LOCAL_NAMES", '["testserver", "t"]')
    if os.environ.get("DELORA_TEST_BACKEND") == "postgres":
        gen = _postgres_database()
        monkeypatch.setenv("DATABASE_URL", next(gen))
        yield
        gen.close()
        return
    db = tmp_path_factory.mktemp("db") / "delora.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    yield


@pytest.fixture(autouse=True)
def _refusals_are_described(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every refusal that any test gets must stand in the API's description (Q-9)."""
    ask = TestClient.request

    def request(self: TestClient, *args: Any, **kw: Any) -> Any:
        answer = ask(self, *args, **kw)
        if answer.status_code >= 400 and getattr(self.app, "title", None) == "DeLoRA-Shield API":
            missing = undescribed(answer)
            assert missing is None, missing
        return answer

    monkeypatch.setattr(TestClient, "request", request)


@contextmanager
def running_worker(settings: Settings, **kw: object) -> Iterator[object]:
    """A real worker (delora_worker.Worker) polling quickly, stopped on exit."""
    from delora_worker.worker import Worker

    w = Worker(settings, poll_s=0.05, **kw)  # type: ignore[arg-type]
    thread = w.start_in_thread()
    try:
        yield w
    finally:
        w.stop()
        thread.join(timeout=60)
        assert not thread.is_alive(), "worker did not stop"


__all__ = ["Path", "running_worker"]
