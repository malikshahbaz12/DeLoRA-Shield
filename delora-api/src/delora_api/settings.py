"""API settings (pydantic-settings). Every field can be set from the environment with the
``DELORA_API_`` prefix, e.g. ``DELORA_API_RUNS_DIR=/data/runs``. The prefix keeps generic names
such as ``HOST`` and ``PORT`` from being picked up from unrelated tools."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Literal, Self

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Vite dev server (5173) and `vite preview` (4173), on both loopback spellings.
DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DELORA_API_", extra="ignore", populate_by_name=True
    )

    RUNS_DIR: Path = Field(default=Path("runs"), description="Root of run artifacts (read only).")
    POLICIES_DIR: Path = Field(default=Path("policies"), description="Firewall policy files.")
    ACTIVE_POLICY: str = Field(
        default="default.yaml", description="Active policy file in POLICIES_DIR."
    )
    HOST: str = Field(default="127.0.0.1", description="Bind address; loopback only by default.")
    PORT: int = Field(default=8000, ge=1, le=65535)
    LOCAL_NAMES: list[str] = Field(
        default_factory=list,
        description="Local mode: further names of this computer the API answers to, a JSON list,"
        ' e.g. ["console.test"]. localhost and loopback addresses need no entry; every other name'
        " is refused (ADR-030).",
    )
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: list(DEFAULT_CORS_ORIGINS))
    LAB_ENABLED: bool = Field(
        default=False,
        # DELORA_LAB_ENABLED is the name the console's "lab disabled" panel prints (I-21).
        validation_alias=AliasChoices(
            "LAB_ENABLED", "DELORA_LAB_ENABLED", "DELORA_API_LAB_ENABLED"
        ),
        description="Detection Lab job queue (I-15); off by default.",
    )
    LAB_SYNTHETIC_POLICY: Path = Field(
        default=Path("experiments/lab/synthetic_policy.yaml"),
        description="Policy for synthetic lab runs (calibrated on the synthetic generator).",
    )
    LAB_REAL_CONFIG: Path = Field(
        default=Path("experiments/configs/demo_40.yaml"),
        description="Base experiment config for real lab runs (form values override it).",
    )
    LIVE_ENABLED: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "LIVE_ENABLED", "DELORA_LIVE_ENABLED", "DELORA_API_LIVE_ENABLED"
        ),
        description="Live runs: nodes on other computers send their updates (ADR-023). Off by"
        " default; needs a running worker.",
    )
    LIVE_CONFIG_DIR: Path = Field(
        default=Path("experiments/live"),
        description="Settings of live runs, one file per model: <model>.yaml.",
    )
    LIVE_MAX_UPDATE_BYTES: int = Field(
        default=64 * 1024**2,
        ge=1024,
        le=1024**3,
        description="Largest update a node may send (64 MiB; an r=8 TinyLlama update is ~5 MiB).",
    )
    EVENTS_POLL_S: float = Field(default=1.0, gt=0.0, description="Artifact tailer interval.")
    CHAIN_RPC_URL: str | None = Field(default=None, description="JSON-RPC endpoint (M5).")
    CHAIN_ID: int | None = Field(default=None, description="31337 Anvil, 421614 Arbitrum Sepolia.")
    CHAIN_CONTRACTS: dict[str, str] = Field(
        default_factory=dict, description='Contract addresses by name, JSON: {"Staking": "0x.."}.'
    )
    CHAIN_REPORTER: str | None = Field(default=None, description="Authorised reporter address.")
    CHAIN_SIMULATED: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "CHAIN_SIMULATED", "DELORA_CHAIN_SIMULATED", "DELORA_API_CHAIN_SIMULATED"
        ),
        description="Show the chain view in simulated mode (watermarked); no chain is contacted.",
    )
    GATES_FILE: Path = Field(
        default=Path("experiments/gates.yaml"), description="Benchmark gate definitions."
    )
    INDEX_TTL_S: float = Field(
        default=2.0, ge=0.0, description="Seconds a RUNS_DIR scan is reused before rescanning."
    )
    MODE: Literal["local", "server"] = Field(
        default="local",
        validation_alias=AliasChoices("DELORA_MODE", "DELORA_API_MODE"),
        description="local: one machine, migrations applied at start; server: shared deployment,"
        " migrations applied explicitly (python -m delora_api db upgrade).",
    )
    DATABASE_URL: str = Field(
        default="sqlite:///data/delora.db",
        validation_alias=AliasChoices(
            "DATABASE_URL", "DELORA_DATABASE_URL", "DELORA_API_DATABASE_URL"
        ),
        description="SQLAlchemy URL: sqlite:///path or postgresql://user:pass@host/db.",
    )
    WORKER_CONCURRENCY: int = Field(
        default=1,
        ge=1,
        le=16,
        validation_alias=AliasChoices("DELORA_WORKER_CONCURRENCY", "DELORA_API_WORKER_CONCURRENCY"),
        description="Jobs one worker runs at the same time.",
    )
    JOB_HEARTBEAT_S: float = Field(
        default=5.0, gt=0.0, description="Seconds between worker heartbeats."
    )
    JOB_STALE_S: float = Field(
        default=30.0, gt=0.0, description="A running job with an older heartbeat is interrupted."
    )
    ONE_CORE: bool = Field(
        default=True,
        description="Keep the threads of the API on one processor core (Linux). Python runs one"
        " at a time, and changing between cores costs more than it brings.",
    )
    JOB_EVENTS_POLL_S: float = Field(
        default=0.1, gt=0.0, description="Seconds between the API's reads of new job events."
    )

    SECRET_KEY: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("DELORA_SECRET_KEY", "DELORA_API_SECRET_KEY"),
        description="Server mode: key that signs session cookies (32+ random characters, e.g."
        " `python -c 'import secrets; print(secrets.token_urlsafe(48))'`). Unused in local mode.",
    )
    SESSION_IDLE_S: int = Field(
        default=12 * 3600,
        ge=60,
        le=7 * 24 * 3600,
        validation_alias=AliasChoices("DELORA_SESSION_IDLE_S", "DELORA_API_SESSION_IDLE_S"),
        description="Server mode: a session unused for this many seconds is signed out.",
    )
    REQUIRE_SECOND_FACTOR: Literal["none", "admin", "all"] = Field(
        default="none",
        validation_alias=AliasChoices(
            "DELORA_REQUIRE_SECOND_FACTOR", "DELORA_API_REQUIRE_SECOND_FACTOR"
        ),
        description="Server mode: who must set up a second factor before the console opens"
        " (ADR-027). Everybody may.",
    )
    COOKIE_SECURE: bool = Field(
        default=True,
        validation_alias=AliasChoices("DELORA_COOKIE_SECURE", "DELORA_API_COOKIE_SECURE"),
        description="Server mode: send the session cookie over HTTPS only (and with the __Host-"
        " prefix). Turn off only for a plain-HTTP test on loopback.",
    )

    IMPORT_MAX_FILES: int = Field(
        default=50_000,
        ge=1,
        description="delora-admin import-run: most files a run bundle may hold (P1-09).",
    )
    IMPORT_MAX_BYTES: int = Field(
        default=8 * 1024**3,
        ge=1,
        description="delora-admin import-run: most uncompressed bytes in a bundle (8 GiB).",
    )
    IMPORT_MAX_FILE_BYTES: int = Field(
        default=256 * 1024**2,
        ge=1,
        description="delora-admin import-run: largest single file in a bundle (256 MiB).",
    )

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        validation_alias=AliasChoices("DELORA_LOG_LEVEL", "DELORA_API_LOG_LEVEL"),
        description="Level of the JSON logs of the API, the worker and delora-admin (I-34).",
    )
    SHUTDOWN_GRACE_S: float = Field(
        default=30.0,
        ge=0.0,
        le=3600.0,
        validation_alias=AliasChoices("DELORA_SHUTDOWN_GRACE_S", "DELORA_API_SHUTDOWN_GRACE_S"),
        description="On SIGTERM: seconds the API waits for open requests and the worker waits for"
        " its running rounds before it marks them interrupted and exits (I-34).",
    )
    METRICS_TOKEN: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("DELORA_METRICS_TOKEN", "DELORA_API_METRICS_TOKEN"),
        description="Server mode: bearer token Prometheus sends to scrape /metrics (32+"
        " characters). Unset: /metrics answers 404 in server mode. Local mode needs none (I-34).",
    )

    @model_validator(mode="after")
    def _local_mode_is_loopback(self) -> Self:
        """Local mode has no accounts, so it may only listen on a loopback address (I-33)."""
        if self.MODE == "local" and not is_loopback(self.HOST):
            raise ValueError(
                f"DELORA_MODE=local has no sign-in and listens on loopback only; HOST={self.HOST!r}"
                " is not a loopback address. Use DELORA_MODE=server to serve other machines."
            )
        return self

    def server_secret_problems(self) -> list[str]:
        """Reasons server mode must not start with these settings (empty when it may)."""
        if self.MODE != "server":
            return []
        problems = []
        key = self.SECRET_KEY.get_secret_value() if self.SECRET_KEY else ""
        if not key:
            problems.append("DELORA_SECRET_KEY is not set")
        elif _is_placeholder(key):
            problems.append("DELORA_SECRET_KEY is a placeholder value")
        elif len(key) < MIN_SECRET_LEN:
            problems.append(f"DELORA_SECRET_KEY is shorter than {MIN_SECRET_LEN} characters")
        token = self.METRICS_TOKEN.get_secret_value() if self.METRICS_TOKEN else None
        if token is not None and (_is_placeholder(token) or len(token) < MIN_SECRET_LEN):
            problems.append(
                f"DELORA_METRICS_TOKEN is a placeholder or shorter than {MIN_SECRET_LEN} characters"
            )
        if _is_placeholder(self.DATABASE_URL):
            problems.append("DATABASE_URL still holds the CHANGE_ME password of .env.example")
        return problems

    def runs_root(self) -> Path:
        return self.RUNS_DIR.expanduser().resolve()

    def gates_file(self) -> Path:
        return self.GATES_FILE.expanduser().resolve()

    def policies_root(self) -> Path:
        return self.POLICIES_DIR.expanduser().resolve()


MIN_SECRET_LEN = 32
#: values shipped in .env.example, compose files and docs, never acceptable in server mode
PLACEHOLDERS = ("change_me", "change-me", "changeme", "replace-me", "secret", "example")


def _is_placeholder(value: str) -> bool:
    low = value.lower()
    return any(p in low for p in PLACEHOLDERS)


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
