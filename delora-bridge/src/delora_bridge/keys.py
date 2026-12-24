"""Keys: the operator, the reporter, the arbiter and one wallet per client.

* A key is read from an encrypted keystore file (the standard JSON format, version 3, which `cast
  wallet import` writes too). Its passphrase comes from the environment or from a file, never from
  the command line, and no message or log line ever holds a key or a passphrase.
* A client's wallet is derived: HMAC-SHA256 of the master seed over the run and the client's name.
  So the wallets of a run can be made again from the seed file alone, and nothing about them but
  their address is stored.
* The arbiter's key is a file of its own with a passphrase of its own, read by `resolve-appeal`
  only: who reports must not decide the appeal.
* On chain 31337, and only there, Anvil's public accounts are used when no files are set.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from eth_account import Account
from eth_account.signers.local import LocalAccount

from delora_bridge.settings import LOCAL_CHAIN, BridgeSettings, ConfigError, read_secret
from delora_common.logging_utils import get_logger

log = get_logger("bridge.keys")

#: Known to everybody (it is in Foundry's documentation and in script/DeployLocal.s.sol).
ANVIL_MNEMONIC = "test test test test test test test test test test test junk"
ANVIL_ROLES = {"operator": 0, "reporter": 1, "arbiter": 2}
ANVIL_SEED = hashlib.sha256(b"delora-shield: wallets of a local chain, not a secret").digest()
#: scrypt with this many rounds takes about a second; that is the point of it
KEYSTORE_FILES = {
    "operator": "operator.json",
    "reporter": "reporter.json",
    "seed": "clients-seed.json",
    "arbiter": "arbiter.json",
}


def _anvil(role: str) -> LocalAccount:
    Account.enable_unaudited_hdwallet_features()
    account: LocalAccount = Account.from_mnemonic(
        ANVIL_MNEMONIC, account_path=f"m/44'/60'/0'/0/{ANVIL_ROLES[role]}"
    )
    return account


def _open(path: Path, passphrase: str, name: str) -> bytes:
    """The secret in a keystore file. Every failure gets a message of our own."""
    path = path.expanduser()
    try:
        document: Any = json.loads(path.read_text(encoding="utf-8"))
        if path.stat().st_mode & 0o077:
            log.warning(
                "keystore can be read by other users of this computer",
                extra={"file": path.name, "wanted": "chmod 600"},
            )
    except (OSError, ValueError) as exc:
        raise ConfigError(
            f"DELORA_BRIDGE_{name}: {path} is not a keystore file ({type(exc).__name__})"
        ) from None
    try:
        return bytes(Account.decrypt(document, passphrase))
    except Exception as exc:  # any of several, and their text may quote what they were given
        raise ConfigError(
            f"DELORA_BRIDGE_{name}: the passphrase does not open {path} ({type(exc).__name__})"
        ) from None


@dataclass(frozen=True)
class Keyring:
    """The keys of the running bridge. Never printed: ``repr`` shows addresses only."""

    operator: LocalAccount = field(repr=False)
    reporter: LocalAccount = field(repr=False)
    _seed: bytes = field(repr=False)

    def __str__(self) -> str:
        return f"Keyring(operator={self.operator.address}, reporter={self.reporter.address})"

    __repr__ = __str__

    def client(self, run_id: str, client_id: str) -> LocalAccount:
        """The wallet of a client of a run; the same one every time."""
        key = self._derive(b"client/v1", run_id, client_id)
        account: LocalAccount = Account.from_key(key)
        return account

    def salt(self, deployment_id: str, run_id: str, round_id: str, client_id: str) -> bytes:
        """The salt of a commitment. Derived, so that a restart can still reveal."""
        return self._derive(b"salt/v1", deployment_id, run_id, round_id, client_id)

    def _derive(self, purpose: bytes, *parts: str) -> bytes:
        message = b"\0".join([b"delora-shield", purpose, *(p.encode() for p in parts)])
        return hmac.new(self._seed, message, hashlib.sha256).digest()


def _any_files(s: BridgeSettings) -> bool:
    return any((s.OPERATOR_KEYSTORE, s.REPORTER_KEYSTORE, s.SEED_KEYSTORE))


def service_keys(s: BridgeSettings) -> Keyring:
    """The keys of `run`, `enrol` and `appeal`: the operator's, the reporter's and the clients'."""
    if s.CHAIN_ID == LOCAL_CHAIN and not _any_files(s):
        return Keyring(_anvil("operator"), _anvil("reporter"), ANVIL_SEED)
    missing = [
        name
        for name, value in (
            ("OPERATOR_KEYSTORE", s.OPERATOR_KEYSTORE),
            ("REPORTER_KEYSTORE", s.REPORTER_KEYSTORE),
            ("SEED_KEYSTORE", s.SEED_KEYSTORE),
        )
        if value is None
    ]
    if missing:
        raise ConfigError(
            f"chain {s.CHAIN_ID} needs keys of your own: set "
            + ", ".join(f"DELORA_BRIDGE_{m}" for m in missing)
            + " (`delora-bridge keys` makes the files). Anvil's accounts are public and are used on"
            f" chain {LOCAL_CHAIN} only."
        )
    assert s.OPERATOR_KEYSTORE and s.REPORTER_KEYSTORE and s.SEED_KEYSTORE
    passphrase = read_secret(s.PASSPHRASE, s.PASSPHRASE_FILE, "PASSPHRASE")
    return Keyring(
        Account.from_key(_open(s.OPERATOR_KEYSTORE, passphrase, "OPERATOR_KEYSTORE")),
        Account.from_key(_open(s.REPORTER_KEYSTORE, passphrase, "REPORTER_KEYSTORE")),
        _open(s.SEED_KEYSTORE, passphrase, "SEED_KEYSTORE"),
    )


def arbiter_key(s: BridgeSettings) -> LocalAccount:
    """The key of `resolve-appeal`."""
    if s.ARBITER_KEYSTORE is None:
        if s.CHAIN_ID == LOCAL_CHAIN and not _any_files(s):
            return _anvil("arbiter")
        raise ConfigError("set DELORA_BRIDGE_ARBITER_KEYSTORE to decide an appeal")
    passphrase = read_secret(s.ARBITER_PASSPHRASE, s.ARBITER_PASSPHRASE_FILE, "ARBITER_PASSPHRASE")
    account: LocalAccount = Account.from_key(
        _open(s.ARBITER_KEYSTORE, passphrase, "ARBITER_KEYSTORE")
    )
    return account


# ---------------------------------------------------------------- making the files


def _inside_a_repository(folder: Path) -> Path | None:
    for parent in (folder, *folder.parents):
        if (parent / ".git").exists():
            return parent
    return None


def create(folder: Path, name: str, passphrase: str) -> tuple[Path, str]:
    """A new random key in an encrypted file only its owner can read. Returns the file and the
    address; never replaces a file, because the key in it cannot be made again."""
    folder = folder.expanduser().resolve()
    if repository := _inside_a_repository(folder):
        raise ConfigError(
            f"{folder} is inside the repository {repository}: choose a folder outside it"
        )
    if len(passphrase) < 12 or re.fullmatch(r"\s*", passphrase):
        raise ConfigError("the passphrase needs 12 characters or more")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / KEYSTORE_FILES[name]
    key = secrets.token_bytes(32)
    document = Account.encrypt(key, passphrase)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise ConfigError(f"{path} exists already; nothing was changed") from None
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(document, fh)
    account: LocalAccount = Account.from_key(key)
    return path, account.address
