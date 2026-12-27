"""Engine and session factory for ``DATABASE_URL`` (SQLite or PostgreSQL)."""

from __future__ import annotations

import datetime as dt
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

SQLITE_BUSY_TIMEOUT_MS = 30_000


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def normalise_url(url: str) -> str:
    """Use the psycopg 3 driver for plain ``postgresql://`` URLs; create SQLite's folder."""
    u = make_url(url)
    if u.drivername in ("postgresql", "postgres"):
        u = u.set(drivername="postgresql+psycopg")
    if u.drivername.startswith("sqlite") and u.database not in (None, "", ":memory:"):
        Path(u.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
    return u.render_as_string(hide_password=False)


def _use_wal(cur: Any) -> None:
    """Switch the file to WAL, which lets the API read while the worker writes.

    SQLite does not apply its busy timeout to this switch: when the API and the worker open a new
    database at the same moment, one of them is told "database is locked" at once. So wait here.
    """
    end = time.monotonic() + SQLITE_BUSY_TIMEOUT_MS / 1000
    while True:
        try:
            cur.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() >= end:
                raise
            time.sleep(0.02)


def _sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
    cur = dbapi_conn.cursor()
    cur.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
    _use_wal(cur)
    cur.execute("PRAGMA foreign_keys=ON")  # off by default in SQLite
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


def make_engine(url: str) -> Engine:
    url = normalise_url(url)
    if url.startswith("sqlite"):
        engine = create_engine(
            url, connect_args={"check_same_thread": False, "timeout": 30}, future=True
        )
        event.listen(engine, "connect", _sqlite_pragmas)
        return engine
    return create_engine(url, pool_pre_ping=True, future=True)


class Database:
    """One engine plus a session factory. ``with db.session() as s:`` commits on success;
    ``with db.reading() as s:`` is for a single question."""

    def __init__(self, url: str) -> None:
        self._raw_url = url
        self._engine: Engine | None = None
        self._factory: sessionmaker[Session] | None = None
        self._reader: sessionmaker[Session] | None = None

    @property
    def url(self) -> str:
        # Normalising creates SQLite's folder, so it happens on first use, not on construction
        # (building the app, e.g. to write openapi.json, must not create data/).
        return normalise_url(self._raw_url)

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            engine = make_engine(self.url)
            alone = engine.execution_options(isolation_level="AUTOCOMMIT")
            self._factory = sessionmaker(engine, expire_on_commit=False)
            self._reader = sessionmaker(alone, expire_on_commit=False)
            self._engine = engine  # last: another thread may be looking
        return self._engine

    @property
    def dialect(self) -> str:
        return make_url(normalise_url(self._raw_url)).get_dialect().name

    @contextmanager
    def session(self) -> Iterator[Session]:
        self.engine  # noqa: B018 - creates the factory on first use
        assert self._factory is not None
        with self._factory() as s, s.begin():
            yield s

    @contextmanager
    def reading(self) -> Iterator[Session]:
        """For one question that changes nothing. No transaction is opened and closed around it,
        which would ask the database three times. What has to agree belongs in ``session()``."""
        self.engine  # noqa: B018 - creates the factory on first use
        assert self._reader is not None
        with self._reader() as s:
            yield s

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
