"""P5-01, P5-02: settings that are refused with a reason, keys that are read from encrypted files,
and no key or passphrase in a message, a log line or a printed object (threat CR1)."""

from __future__ import annotations

import io
import json
import stat
from pathlib import Path

import pytest
from eth_account import Account
from pydantic import ValidationError

from delora_bridge import keys as keyfiles
from delora_bridge.keys import Keyring, arbiter_key, service_keys
from delora_bridge.settings import BridgeSettings, ConfigError, read_secret

PASSPHRASE = "correct horse battery staple"
WRONG = "a wrong passphrase, not to be shown"


# ---------------------------------------------------------------- settings


def test_the_settings_of_a_local_chain_need_no_file() -> None:
    s = BridgeSettings()
    assert (s.CHAIN_ID, s.confirmations, s.STORE, s.AUTO_ATTACH) == (31337, 1, "local", "off")
    assert s.deployment_file() == Path("delora-contracts/deployments/31337.json")


def test_a_public_chain_asks_for_more_confirmations() -> None:
    assert BridgeSettings(CHAIN_ID=421614).confirmations == 10
    assert BridgeSettings(CHAIN_ID=421614, CONFIRMATIONS=3).confirmations == 3


def test_a_chain_with_real_money_is_refused() -> None:
    with pytest.raises(ValidationError, match="must be 31337"):
        BridgeSettings(CHAIN_ID=42161)


def test_the_clock_is_moved_on_a_local_chain_only() -> None:
    assert BridgeSettings(FAST_FORWARD=True).FAST_FORWARD
    with pytest.raises(ValidationError, match="works on chain 31337 only"):
        BridgeSettings(CHAIN_ID=421614, FAST_FORWARD=True)


def test_only_the_host_of_the_node_is_shown() -> None:
    s = BridgeSettings(RPC_URL="https://name:word@arb.example.com:8443/v2/a-providers-key?t=1")
    assert s.rpc_host == "https://arb.example.com:8443"
    for text in (repr(s), str(s.public())):
        assert "providers-key" not in text and "word" not in text


def test_a_wrong_setting_is_named_without_what_it_held(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DELORA_BRIDGE_PASSPHRASE", PASSPHRASE)
    monkeypatch.setenv("DELORA_BRIDGE_MAX_ATTEMPTS", "0")
    with pytest.raises(ValidationError) as refused:
        BridgeSettings()
    assert "MAX_ATTEMPTS" in str(refused.value) and PASSPHRASE not in str(refused.value)


def test_a_secret_comes_from_the_environment_or_a_file(tmp_path: Path) -> None:
    file = tmp_path / "passphrase"
    file.write_text(" with spaces \n")
    assert read_secret(None, file, "PASSPHRASE") == " with spaces "  # only the line break goes
    both = BridgeSettings(PASSPHRASE="from the environment")
    assert read_secret(both.PASSPHRASE, file, "PASSPHRASE") == "from the environment"
    file.write_text("\n")
    with pytest.raises(ConfigError, match="is empty"):
        read_secret(None, file, "PASSPHRASE")
    with pytest.raises(ConfigError, match="cannot be read"):
        read_secret(None, tmp_path / "missing", "PASSPHRASE")
    with pytest.raises(ConfigError, match="set DELORA_BRIDGE_PASSPHRASE_FILE"):
        read_secret(None, None, "PASSPHRASE")


# ---------------------------------------------------------------- wallets of the clients


def test_a_wallet_can_be_made_again_and_belongs_to_one_client_of_one_run() -> None:
    keys = service_keys(BridgeSettings())
    mine = keys.client("run-a", "client-00").address
    assert service_keys(BridgeSettings()).client("run-a", "client-00").address == mine
    others = {
        keys.client("run-a", "client-01").address,
        keys.client("run-b", "client-00").address,
        Keyring(keys.operator, keys.reporter, b"another seed").client("run-a", "client-00").address,
    }
    assert len(others | {mine}) == 4


def test_names_that_run_together_are_kept_apart() -> None:
    keys = service_keys(BridgeSettings())
    assert keys.client("run-1", "1-a").address != keys.client("run-11", "-a").address


def test_a_salt_is_no_key_and_differs_per_round_and_deployment() -> None:
    keys = service_keys(BridgeSettings())
    salt = keys.salt("d1", "run-a", "round-000", "client-00")
    assert salt == keys.salt("d1", "run-a", "round-000", "client-00") and len(salt) == 32
    assert salt != keys.salt("d1", "run-a", "round-001", "client-00")
    assert salt != keys.salt("d2", "run-a", "round-000", "client-00")
    assert Account.from_key(salt).address != keys.client("run-a", "client-00").address


def test_printed_keys_show_addresses_only() -> None:
    keys = service_keys(BridgeSettings())
    for text in (repr(keys), str(keys), f"{keys}"):
        assert keys.operator.address in text
        assert bytes(keys.operator.key).hex() not in text
        assert keyfiles.ANVIL_SEED.hex() not in text and str(keyfiles.ANVIL_SEED) not in text


# ---------------------------------------------------------------- key files


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The four files, made once: opening or making one takes about a second on purpose."""
    out = tmp_path_factory.mktemp("keys")
    for name in ("operator", "reporter", "seed", "arbiter"):
        keyfiles.create(out, name, PASSPHRASE)
    return out


def _settings(folder: Path, passphrase: str = PASSPHRASE) -> BridgeSettings:
    return BridgeSettings(
        CHAIN_ID=421614,
        OPERATOR_KEYSTORE=folder / "operator.json",
        REPORTER_KEYSTORE=folder / "reporter.json",
        SEED_KEYSTORE=folder / "clients-seed.json",
        ARBITER_KEYSTORE=folder / "arbiter.json",
        PASSPHRASE=passphrase,
        ARBITER_PASSPHRASE=passphrase,
    )


def test_the_files_open_with_their_passphrase(folder: Path) -> None:
    keys = service_keys(_settings(folder))
    named = json.loads((folder / "operator.json").read_text())["address"]
    assert keys.operator.address.lower() == f"0x{named.removeprefix('0x').lower()}"
    arbiter = arbiter_key(_settings(folder))
    assert len({keys.operator.address, keys.reporter.address, arbiter.address}) == 3


def test_a_wrong_passphrase_is_not_shown(folder: Path, logged: io.StringIO) -> None:
    with pytest.raises(ConfigError, match="the passphrase does not open") as refused:
        service_keys(_settings(folder, WRONG))
    assert refused.value.__cause__ is None and refused.value.__suppress_context__
    for text in (str(refused.value), logged.getvalue()):
        assert WRONG not in text


def test_a_file_that_others_can_read_is_told(
    folder: Path, tmp_path: Path, logged: io.StringIO
) -> None:
    loose = tmp_path / "arbiter.json"
    loose.write_bytes((folder / "arbiter.json").read_bytes())
    loose.chmod(0o644)
    arbiter_key(BridgeSettings(ARBITER_KEYSTORE=loose, ARBITER_PASSPHRASE=PASSPHRASE))
    line = json.loads(logged.getvalue())
    assert "can be read by other users" in line["msg"] and line["wanted"] == "chmod 600"
    assert PASSPHRASE not in logged.getvalue()


def test_a_key_file_is_its_owners_and_is_never_replaced(tmp_path: Path) -> None:
    folder = tmp_path / "new" / "keys"
    path, address = keyfiles.create(folder, "operator", PASSPHRASE)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert Account.from_key(Account.decrypt(json.loads(path.read_text()), PASSPHRASE)).address == (
        address
    )
    before = path.read_bytes()
    with pytest.raises(ConfigError, match="exists already"):
        keyfiles.create(folder, "operator", PASSPHRASE)
    assert path.read_bytes() == before


def test_a_key_file_does_not_go_into_a_repository(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    with pytest.raises(ConfigError, match="inside the repository"):
        keyfiles.create(tmp_path / "deep" / "keys", "operator", PASSPHRASE)
    assert not (tmp_path / "deep").exists()


def test_a_short_passphrase_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="12 characters"):
        keyfiles.create(tmp_path / "keys", "operator", "short")


# ---------------------------------------------------------------- the public accounts of Anvil


def test_anvils_accounts_are_used_on_a_local_chain_only() -> None:
    keys = service_keys(BridgeSettings())
    assert keys.operator.address == "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
    assert keys.reporter.address == "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
    assert arbiter_key(BridgeSettings()).address == "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC"
    with pytest.raises(ConfigError, match="needs keys of your own"):
        service_keys(BridgeSettings(CHAIN_ID=421614))
    with pytest.raises(ConfigError, match="ARBITER_KEYSTORE"):
        arbiter_key(BridgeSettings(CHAIN_ID=421614))


def test_one_missing_file_is_named(folder: Path) -> None:
    s = _settings(folder).model_copy(update={"SEED_KEYSTORE": None})
    with pytest.raises(ConfigError, match="set DELORA_BRIDGE_SEED_KEYSTORE"):
        service_keys(s)
