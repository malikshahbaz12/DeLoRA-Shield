"""Fixtures of the bridge's tests. Every test has a database of its own and none of the settings of
the person who runs it. No test needs a chain, a network or a key of anybody, except those in
test_bridge_anvil.py, which start a chain of their own.

SQLite by default. With ``DELORA_TEST_BACKEND=postgres`` and ``DELORA_TEST_POSTGRES_URL`` set (CI
does this), each test gets a fresh PostgreSQL database instead, created and dropped around it.
"""

from __future__ import annotations

import io
import logging
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).parent))
from fake_chain import DEPLOYMENT, FakeChain

from delora_api.db import Database, migrate
from delora_api.settings import Settings
from delora_bridge import rehearsal
from delora_bridge.records import Records
from delora_common.logging_utils import JsonFormatter, get_logger
from delora_common.policy import load_policy

REPO = Path(__file__).resolve().parents[2]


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
def _own_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in list(os.environ):
        if name.startswith("DELORA_") and not name.startswith("DELORA_TEST_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(REPO)  # the default paths of a checkout: policies, the contracts' addresses
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(tmp_path / "runs"))
    # the test client calls itself testserver, which is no name of this computer (ADR-030)
    monkeypatch.setenv("DELORA_API_LOCAL_NAMES", '["testserver", "t"]')
    if os.environ.get("DELORA_TEST_BACKEND") == "postgres":
        gen = _postgres_database()
        monkeypatch.setenv("DATABASE_URL", next(gen))
        yield
        gen.close()
        return
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'bridge.db'}")
    yield


@pytest.fixture
def api() -> Settings:
    return Settings()


@pytest.fixture
def db(api: Settings) -> Iterator[Database]:
    migrate.upgrade(api.DATABASE_URL)
    database = Database(api.DATABASE_URL)
    yield database
    database.dispose()


@pytest.fixture
def records(db: Database) -> Records:
    """What the bridge knows about the contracts of the chain in memory."""
    out = Records(db, DEPLOYMENT)
    out.seen()
    return out


@pytest.fixture
def logged() -> Iterator[io.StringIO]:
    """Every line that the program logs, as it is written."""
    get_logger("bridge")
    root, out = logging.getLogger("delora"), io.StringIO()
    handler, level = logging.StreamHandler(out), root.level
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield out
    root.removeHandler(handler)
    root.setLevel(level)


@pytest.fixture
def chain() -> FakeChain:
    return FakeChain()


@pytest.fixture
def run(api: Settings) -> str:
    """A generated run of three rounds that the firewall judged: ten clients, four of them a ring.
    The ring is Quarantined twice and Blocked in the third round; in the second round client-00
    sends another file than it declared."""
    return rehearsal.make_run(
        api.runs_root(), load_policy(REPO / rehearsal.POLICY), name="rehearsal"
    )
