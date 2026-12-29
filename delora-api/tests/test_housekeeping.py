"""What the API does beside its answers: it loads what the first page needs, and it clears up (Q-11)."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update
from test_auth_i33 import server_settings, sign_in

from delora_api import housekeeping
from delora_api.app import create_app
from delora_api.db import AuthSession, migrate, utcnow

V1 = "/api/v1"

#: in a process of its own: here some other test has loaded PyTorch long ago
FIRST_PAGE = """
import sys, threading, time
from fastapi.testclient import TestClient
from delora_api.app import create_app

class Watch:
    by = None
    def find_spec(self, name, path=None, target=None):
        if name == "torch" and Watch.by is None:
            Watch.by = threading.current_thread().name
        return None

sys.meta_path.insert(0, Watch())
assert "torch" not in sys.modules
app = create_app()
with TestClient(app) as c:
    start = time.perf_counter()
    assert c.get("/api/v1/healthz").status_code == 200
    print("healthz", time.perf_counter() - start)
    end = time.monotonic() + 60
    while any(t.name == "first-page" for t in threading.enumerate()) and time.monotonic() < end:
        time.sleep(0.05)
    print("by", Watch.by)
    start = time.perf_counter()
    assert c.get("/api/v1/capabilities").status_code == 200
    print("capabilities", time.perf_counter() - start)
"""


def test_the_first_answer_does_not_import_torch(tmp_path: Path) -> None:
    r = subprocess.run(
        [sys.executable, "-c", FIRST_PAGE],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-2000:]
    said = dict(line.split(" ", 1) for line in r.stdout.splitlines())
    assert said["by"] == "first-page"
    assert float(said["healthz"]) < 1.0
    assert float(said["capabilities"]) < 0.5  # it was 1.4 s


def test_a_fault_while_loading_does_not_stop_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: Any, **__: Any) -> None:
        raise OSError("a library is missing")

    monkeypatch.setattr(housekeeping.capabilities, "build", broken)
    housekeeping.load_first_page(object())  # type: ignore[arg-type]


def ids(app: Any) -> set[str]:
    with app.state.db.session() as s:
        return set(s.scalars(select(AuthSession.id)))


def _until(done: Any, what: str) -> None:
    end = time.monotonic() + 20
    while not done():
        assert time.monotonic() < end, what
        time.sleep(0.05)


def test_old_sessions_are_deleted_at_the_start(tmp_path: Path) -> None:
    settings = server_settings(tmp_path)
    migrate.upgrade(settings.DATABASE_URL)
    app: Any = create_app(settings)
    left = sign_in(app, "left", "viewer")
    at_work = sign_in(app, "at-work", "viewer")
    old = app.state.auth.resolve(left.cookies[app.state.auth.cookie_name])
    long_ago = utcnow() - dt.timedelta(seconds=settings.SESSION_IDLE_S + 60)
    with app.state.db.session() as s:
        s.execute(
            update(AuthSession)
            .where(AuthSession.id == old.session_key)
            .values(last_seen_utc=long_ago)
        )
    assert len(ids(app)) == 2
    with at_work as c:  # the start of the API
        _until(lambda: old.session_key not in ids(app), "the ended session is deleted")
        assert c.get(f"{V1}/experiments").status_code == 200
    assert len(ids(app)) == 1


def test_the_clearing_up_waits_for_the_database_and_comes_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    calls = []

    class Auth:
        def purge_idle_sessions(self) -> int:
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("the database is away")
            return 0

    monkeypatch.setattr(housekeeping, "AGAIN_S", 0.01)

    async def some_time() -> None:
        task = asyncio.create_task(housekeeping.clear_up(Auth(), every_s=0.01))  # type: ignore[arg-type]
        while len(calls) < 4:
            await asyncio.sleep(0.01)
        task.cancel()

    asyncio.run(asyncio.wait_for(some_time(), 10))
