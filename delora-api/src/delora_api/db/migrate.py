"""Alembic, driven from code: ``python -m delora_api db upgrade|downgrade REV|current|history``.

The migration scripts ship inside the package (``delora_api/db/migrations``), so an installed
API can migrate its own database without an ``alembic.ini``.
"""

from __future__ import annotations

import threading
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from delora_api.db.engine import make_engine, normalise_url

MIGRATIONS = Path(__file__).parent / "migrations"
# Alembic's runtime context is process-global: two threads (the API and an in-process worker)
# must never migrate at the same time.
_LOCK = threading.Lock()


def alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    # ConfigParser interpolation: a literal % in a password must be doubled.
    cfg.set_main_option("sqlalchemy.url", normalise_url(url).replace("%", "%%"))
    return cfg


def upgrade(url: str, revision: str = "head") -> None:
    """Migrate to ``revision``. If another process migrated at the same moment (the API and
    the worker starting together), its work is accepted once the schema is at the target."""
    with _LOCK:
        try:
            command.upgrade(alembic_config(url), revision)
        except Exception:
            if revision == "head" and is_current(url):
                return
            raise


def downgrade(url: str, revision: str) -> None:
    with _LOCK:
        command.downgrade(alembic_config(url), revision)


def head_revision() -> str | None:
    return ScriptDirectory.from_config(alembic_config("sqlite://")).get_current_head()


def current_revision(url: str) -> str | None:
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()


def is_current(url: str) -> bool:
    return current_revision(url) == head_revision()
