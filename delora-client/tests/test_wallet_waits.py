"""A wallet that waits for the chain says why it waited in vain."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from delora_client import wallet
from delora_client.wallet import Wallet, WalletError

SENT = bytes.fromhex("ab" * 32)
KEY_IN_URL = "https://sepolia.example/v3/0123456789abcdef"


def _wallet(receipt: Any) -> Wallet:
    """A wallet whose provider answers ``receipt``, or fails with it."""

    def get(_: bytes) -> Any:
        if isinstance(receipt, Exception):
            raise receipt
        return receipt

    w = Wallet.__new__(Wallet)
    w.w3 = SimpleNamespace(eth=SimpleNamespace(get_transaction_receipt=get, block_number=7))
    w.chain_id, w.confirmations, w._url = 31337, 1, KEY_IN_URL
    return w


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wallet, "WAIT_S", 0.3)


def test_a_provider_that_fails_is_named_without_its_address() -> None:
    err = ConnectionError(f"Max retries exceeded with url: {KEY_IN_URL} (connection refused)")
    with pytest.raises(WalletError) as said:
        _wallet(err)._confirmed(SENT, "The deposit")
    text = str(said.value)
    assert text.startswith(f"The deposit was sent, but is not confirmed yet: 0x{SENT.hex()}")
    assert "the provider's last answer: Max retries exceeded" in text
    assert "sepolia.example" not in text and "0123456789abcdef" not in text


def test_a_transaction_that_is_only_slow_blames_nobody() -> None:
    from web3.exceptions import TransactionNotFound

    with pytest.raises(WalletError) as said:
        _wallet(TransactionNotFound("not found"))._confirmed(SENT, "The deposit")
    assert str(said.value).endswith(SENT.hex())


def test_a_confirmed_and_a_failed_transaction() -> None:
    done = {"blockNumber": 7, "status": 1}
    assert _wallet(done)._confirmed(SENT, "The deposit") == "0x" + SENT.hex()
    with pytest.raises(WalletError, match="The deposit failed on the chain"):
        _wallet({**done, "status": 0})._confirmed(SENT, "The deposit")
