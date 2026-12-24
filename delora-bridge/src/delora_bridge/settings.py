"""Settings of the bridge, from the environment with the prefix ``DELORA_BRIDGE_``.

The database, RUNS_DIR, the mode and the log level are those of the API (``delora_api.settings``),
because both programs work on the same data. Keys are files; no setting holds a key.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: Anvil. Its accounts are public, and only its clock may be moved.
LOCAL_CHAIN = 31337
#: The chains of the proposal: a local one and a test network. Real money is out of scope.
CHAINS = {LOCAL_CHAIN: "Anvil", 421614: "Arbitrum Sepolia"}
#: Confirmations when none are set: a local block is final at once, a public one is not.
CONFIRMATIONS = {LOCAL_CHAIN: 1}
CONFIRMATIONS_ELSEWHERE = 10


class ConfigError(RuntimeError):
    """The bridge cannot work with these settings. The message never holds a secret."""


class BridgeSettings(BaseSettings):
    # hide_input_in_errors: a wrong setting is named, but what it held (or the others) is not shown
    model_config = SettingsConfigDict(
        env_prefix="DELORA_BRIDGE_", extra="ignore", hide_input_in_errors=True
    )

    RPC_URL: SecretStr = Field(
        default=SecretStr("http://127.0.0.1:8545"),
        description="JSON-RPC address of the chain. It may hold a provider's key, so only its host"
        " is ever shown.",
    )
    CHAIN_ID: int = Field(
        default=LOCAL_CHAIN, ge=1, description="31337 Anvil, 421614 Arbitrum Sepolia."
    )
    DEPLOYMENT_FILE: Path | None = Field(
        default=None,
        description="Addresses written by the deploy script (default"
        " delora-contracts/deployments/<CHAIN_ID>.json).",
    )
    OPERATOR_KEYSTORE: Path | None = Field(
        default=None, description="Encrypted key that starts and finalises rounds and pays stakes."
    )
    REPORTER_KEYSTORE: Path | None = Field(
        default=None, description="Encrypted key that reports Blocked clients."
    )
    SEED_KEYSTORE: Path | None = Field(
        default=None, description="Encrypted seed that the clients' wallets are derived from."
    )
    ARBITER_KEYSTORE: Path | None = Field(
        default=None,
        description="Encrypted key that decides appeals. Only `resolve-appeal` reads it; keep it"
        " away from the computer that runs the bridge.",
    )
    PASSPHRASE: SecretStr | None = Field(
        default=None, description="Opens the operator's, reporter's and seed files."
    )
    PASSPHRASE_FILE: Path | None = Field(
        default=None, description="File with that passphrase, instead of PASSPHRASE."
    )
    ARBITER_PASSPHRASE: SecretStr | None = Field(
        default=None, description="Opens the arbiter's file."
    )
    ARBITER_PASSPHRASE_FILE: Path | None = Field(
        default=None, description="File with that passphrase, instead of ARBITER_PASSPHRASE."
    )

    COMMIT_SECONDS: int = Field(
        default=120, ge=5, le=30 * 24 * 3600, description="How long clients may commit."
    )
    REVEAL_SECONDS: int = Field(
        default=120, ge=5, le=30 * 24 * 3600, description="How long clients may reveal after that."
    )
    CONFIRMATIONS: int | None = Field(
        default=None,
        ge=1,
        le=1000,
        description="Blocks before a transaction or event counts (default 1 on 31337, 10 elsewhere).",
    )
    POLL_S: float = Field(default=2.0, gt=0, le=600, description="Seconds between two looks.")
    MAX_ATTEMPTS: int = Field(
        default=5, ge=1, le=100, description="Failed attempts before a step is parked."
    )
    BACKOFF_S: float = Field(
        default=2.0, ge=0, le=3600, description="Wait after the first failure; doubles each time."
    )
    REPLACE_AFTER_S: float = Field(
        default=180.0,
        gt=0,
        description="A transaction still waiting after this is sent again with a higher fee.",
    )
    FAST_FORWARD: bool = Field(
        default=False,
        description="Move the clock of a local chain instead of waiting for its windows. Refused"
        " on every other chain.",
    )
    FAST_FORWARD_HOLD_S: float = Field(
        default=0.0,
        ge=0,
        le=3600,
        description="With FAST_FORWARD: real seconds a report stays open for an appeal.",
    )
    AUTO_ATTACH: Literal["off", "live", "new"] = Field(
        default="off",
        description="Runs settled without `attach`: none, live runs (`live`) or all runs (`new`);"
        " always only rounds that finish after the bridge first saw these contracts.",
    )
    STORE: Literal["local", "pinata"] = Field(
        default="local",
        description="Where revealed updates and merged adapters are published: nowhere (their hash"
        " is the address), or on IPFS with Pinata.",
    )
    PINATA_JWT: SecretStr | None = Field(default=None, description="Pinata's key (STORE=pinata).")
    PINATA_JWT_FILE: Path | None = Field(
        default=None, description="File with that key, instead of PINATA_JWT."
    )
    PINATA_GATEWAY: str = Field(
        default="https://gateway.pinata.cloud",
        description="Gateway that files are read back from (your own is faster).",
    )

    @model_validator(mode="after")
    def _known_chain(self) -> Self:
        if self.CHAIN_ID not in CHAINS:
            known = " or ".join(f"{n} ({name})" for n, name in CHAINS.items())
            raise ValueError(f"DELORA_BRIDGE_CHAIN_ID is {self.CHAIN_ID}; it must be {known}")
        if self.FAST_FORWARD and self.CHAIN_ID != LOCAL_CHAIN:
            raise ValueError(
                f"DELORA_BRIDGE_FAST_FORWARD works on chain {LOCAL_CHAIN} only, not on"
                f" {self.CHAIN_ID}"
            )
        return self

    @property
    def confirmations(self) -> int:
        return self.CONFIRMATIONS or CONFIRMATIONS.get(self.CHAIN_ID, CONFIRMATIONS_ELSEWHERE)

    @property
    def rpc_host(self) -> str:
        """The part of the address that may be shown."""
        url = urlsplit(self.RPC_URL.get_secret_value())
        port = f":{url.port}" if url.port else ""
        return f"{url.scheme}://{url.hostname or '?'}{port}"

    def deployment_file(self) -> Path:
        default = Path("delora-contracts/deployments") / f"{self.CHAIN_ID}.json"
        return (self.DEPLOYMENT_FILE or default).expanduser()

    def public(self) -> dict[str, object]:
        """The settings the console and `status` show."""
        return {
            "confirmations": self.confirmations,
            "commit_seconds": self.COMMIT_SECONDS,
            "reveal_seconds": self.REVEAL_SECONDS,
            "fast_forward": self.FAST_FORWARD,
            "auto_attach": self.AUTO_ATTACH,
            "store": self.STORE,
        }


def read_secret(value: SecretStr | None, file: Path | None, name: str) -> str:
    """A passphrase or key from the environment, or from a file whose last line break is not part
    of it."""
    if value is not None and value.get_secret_value():
        return value.get_secret_value()
    if file is None:
        raise ConfigError(f"set DELORA_BRIDGE_{name}_FILE (or DELORA_BRIDGE_{name})")
    try:
        text = file.expanduser().read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(
            f"DELORA_BRIDGE_{name}_FILE cannot be read: {type(exc).__name__}"
        ) from None
    if not text:
        raise ConfigError(f"DELORA_BRIDGE_{name}_FILE is empty")
    return text
