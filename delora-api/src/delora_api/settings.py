"""API settings (pydantic-settings). Every field can be set from the environment with the
``DELORA_API_`` prefix, e.g. ``DELORA_API_RUNS_DIR=/data/runs``. The prefix keeps generic names
such as ``HOST`` and ``PORT`` from being picked up from unrelated tools."""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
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

    def runs_root(self) -> Path:
        return self.RUNS_DIR.expanduser().resolve()

    def gates_file(self) -> Path:
        return self.GATES_FILE.expanduser().resolve()

    def policies_root(self) -> Path:
        return self.POLICIES_DIR.expanduser().resolve()
