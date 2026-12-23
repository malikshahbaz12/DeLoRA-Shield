"""Persistence (I-27): SQLAlchemy 2 models, the engine factory, Alembic migrations and the job queue.

``DATABASE_URL`` defaults to ``sqlite:///data/delora.db``; PostgreSQL (``postgresql+psycopg://``)
is supported and tested in CI. The API and the worker (``delora_worker``) share this package.
"""

from delora_api.db.engine import Database, utcnow
from delora_api.db.models import (
    AuthSession,
    Base,
    Job,
    JobEvent,
    LiveNode,
    LiveRun,
    LiveUpdate,
    Node,
    Scenario,
    SessionRound,
    StudioSession,
    User,
    UserAction,
    WorkerRecord,
)

__all__ = [
    "AuthSession",
    "Base",
    "Database",
    "Job",
    "JobEvent",
    "LiveNode",
    "LiveRun",
    "LiveUpdate",
    "Node",
    "Scenario",
    "SessionRound",
    "StudioSession",
    "User",
    "UserAction",
    "WorkerRecord",
    "utcnow",
]
