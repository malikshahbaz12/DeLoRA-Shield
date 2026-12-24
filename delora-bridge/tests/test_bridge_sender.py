"""P5-03: one transaction per step and never the same one twice, whatever the node or the bridge's
own process does in between. The chain is in memory (fake_chain.py)."""

from __future__ import annotations

import threading
from typing import Any

import pytest
from fake_chain import KEYS, FakeChain

from delora_api.db.models import ChainStep
from delora_bridge import sender as sender_module
from delora_bridge.abi import ContractError
from delora_bridge.chain_client import ChainDownError, NodeError, RefusedError
from delora_bridge.records import Records, StepKey
from delora_bridge.sender import Sender, Want
from delora_bridge.settings import BridgeSettings

RUN = "lab--one"


@pytest.fixture(autouse=True)
def _short_patience(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sender_module, "PATIENCE_S", 0.3)


@pytest.fixture
def state() -> list[str]:
    """What the chain has done: the names of the clients whose call was carried out."""
    return []


def _sender(chain: FakeChain, records: Records, **settings: Any) -> Sender:
    """A sender without a memory of its own, as after a restart."""
    values: dict[str, Any] = {"BACKOFF_S": 0, **settings}
    out = Sender(
        chain,  # type: ignore[arg-type]
        records,
        BridgeSettings(**values),
        account_of=lambda _step: KEYS.operator,
    )
    out.every_s = 0.02
    return out


def _key(name: str) -> StepKey:
    return StepKey(RUN, "round-000", "commit", name)


def _want(state: list[str], name: str = "a") -> Want:
    return Want(
        _key(name),
        KEYS.operator,
        done=lambda: name in state,
        function=lambda: state.append(name),
    )


def _step(records: Records, name: str = "a") -> ChainStep:
    row = records.find_step(_key(name))
    assert row is not None
    return row


def _refuse(name: str) -> RefusedError:
    return RefusedError(ContractError(name), name)


# ---------------------------------------------------------------- once, and only once


def test_a_step_is_sent_once_however_often_it_is_asked_for(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    wants = [_want(state, "a"), _want(state, "b")]
    assert _sender(chain, records).run(wants).settled
    assert state == ["a", "b"] and [tx.nonce for tx in chain.sent] == [0, 1]
    step = _step(records)
    assert (step.status, step.nonce, step.gas_used) == ("confirmed", 0, 21_000)
    assert step.block_number == 1 and step.signer == KEYS.operator.address

    assert _sender(chain, records).run(wants).settled
    assert len(chain.sent) == 2


def test_what_the_chain_shows_as_done_is_not_sent(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    """Also when the database knows nothing of it: the chain is the truth."""
    state.append("a")
    assert _sender(chain, records).run([_want(state)]).settled
    assert chain.sent == [] and _step(records).status == "confirmed"


def test_the_hash_is_written_down_before_the_transaction_goes_out(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.silent = "before"
    with pytest.raises(ChainDownError):
        _sender(chain, records).run([_want(state)])
    step = _step(records)
    assert (step.status, step.nonce) == ("sent", 0) and step.tx_hash is not None
    assert chain.sent == []

    chain.silent = ""
    assert _sender(chain, records).run([_want(state)]).settled
    assert state == ["a"] and [tx.nonce for tx in chain.sent] == [0]


def test_a_transaction_whose_answer_was_lost_is_found_again(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.silent = "after"
    with pytest.raises(ChainDownError):
        _sender(chain, records).run([_want(state)])
    chain.silent = ""
    assert _sender(chain, records).run([_want(state)]).settled
    assert state == ["a"] and len(chain.sent) == 1


def test_a_public_chain_gets_time_before_a_transaction_counts_as_lost(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    """Behind one address there may be several nodes; the one asked may not know it yet."""
    chain.silent = "before"
    with pytest.raises(ChainDownError):
        _sender(chain, records, CHAIN_ID=421614).run([_want(state)])
    chain.silent = ""
    batch = _sender(chain, records, CHAIN_ID=421614).run([_want(state)])
    assert batch.waiting == [_key("a")] and chain.sent == []


def test_nothing_is_sent_after_the_stop_signal(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    sender = _sender(chain, records)
    sender.stop = threading.Event()
    sender.stop.set()
    batch = sender.run([_want(state, "a"), _want(state, "b")])
    assert batch.waiting == [_key("a"), _key("b")] and chain.sent == []


# ---------------------------------------------------------------- blocks


def test_a_step_is_done_after_its_confirmations(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    sender = _sender(chain, records, CHAIN_ID=421614, CONFIRMATIONS=3)
    assert not sender.run([_want(state)]).settled  # in a block, and that one is the newest
    chain.mine()
    assert not sender.run([_want(state)]).settled
    chain.mine()
    assert sender.run([_want(state)]).settled
    assert len(chain.sent) == 1


def test_a_step_whose_block_was_taken_back_is_sent_again(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    assert _sender(chain, records).run([_want(state)]).settled
    chain.take_back(1)
    state.clear()
    assert _sender(chain, records).run([_want(state)]).settled
    assert state == ["a"] and [tx.nonce for tx in chain.sent] == [0, 0]


def test_a_number_that_another_transaction_took_is_not_used_again(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.mining = False
    assert not _sender(chain, records).run([_want(state)]).settled
    chain.use_number(KEYS.operator.address)
    chain.mining = True
    assert _sender(chain, records).run([_want(state)]).settled
    assert state == ["a"] and [tx.nonce for tx in chain.sent] == [0, 1]


# ---------------------------------------------------------------- a contract that says no


def test_a_refusal_costs_no_transaction_and_is_parked_after_the_attempts(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.refusal = _refuse("InvalidRoundPhase")
    sender = _sender(chain, records, MAX_ATTEMPTS=3)
    assert sender.run([_want(state)]).waiting == [_key("a")]
    assert sender.run([_want(state)]).waiting == [_key("a")]
    batch = sender.run([_want(state)])
    assert batch.settled and batch.parked == {_key("a"): "InvalidRoundPhase"}
    assert chain.sent == [] and _step(records).attempts == 3

    # a parked step is left alone until a person says so
    assert sender.run([_want(state)]).parked and chain.simulated == 3
    chain.refusal = None
    assert [s.status for s in records.open_steps()] == ["failed"]
    assert records.retry(RUN) == 1
    assert sender.run([_want(state)]).settled and state == ["a"]


def test_a_failed_step_waits_before_it_is_tried_again(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.refusal = NodeError("insufficient funds for gas")
    sender = _sender(chain, records, BACKOFF_S=60)
    sender.run([_want(state)])
    chain.refusal = None
    assert sender.run([_want(state)]).waiting == [_key("a")]
    assert chain.simulated == 1 and chain.sent == []
    assert _step(records).error == "insufficient funds for gas"


def test_too_early_is_no_failure(chain: FakeChain, records: Records, state: list[str]) -> None:
    chain.refusal = _refuse("WindowStillOpen")
    assert _sender(chain, records, MAX_ATTEMPTS=1).run([_want(state)]).waiting == [_key("a")]
    assert (_step(records).status, _step(records).attempts) == ("pending", 0)


def test_too_late_is_final(chain: FakeChain, records: Records, state: list[str]) -> None:
    chain.refusal = _refuse("WindowExpired")
    batch = _sender(chain, records, MAX_ATTEMPTS=5).run([_want(state)])
    assert batch.parked == {_key("a"): "WindowExpired"} and _step(records).attempts == 1


def test_a_transaction_that_failed_in_its_block_is_sent_anew(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.reverts = True
    sender = _sender(chain, records)
    assert not sender.run([_want(state)]).settled
    assert "transaction refused" in (_step(records).error or "")
    chain.reverts = False
    assert sender.run([_want(state)]).settled
    assert state == ["a"] and [tx.nonce for tx in chain.sent] == [0, 1]


# ---------------------------------------------------------------- a transaction that waits


def test_a_transaction_that_waits_too_long_gets_a_higher_fee(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.mining = False
    sender = _sender(chain, records, REPLACE_AFTER_S=0.05)
    assert not sender.run([_want(state)]).settled
    fees = [tx.fee.max_wei for tx in chain.sent]
    assert len(fees) > 1 and fees == sorted(set(fees))
    assert {tx.nonce for tx in chain.sent} == {0} and len(chain.pool) == 1
    assert len(_step(records).earlier_tx) == len(fees) - 1

    chain.mine()
    assert sender.run([_want(state)]).settled and state == ["a"]


def test_the_transaction_with_the_lower_fee_may_be_the_one_that_is_mined(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.mining = False
    sender = _sender(chain, records)
    sender.run([_want(state)])
    first = _step(records).tx_hash
    assert first is not None
    second = sender.replace(_step(records), KEYS.operator)
    assert second != first and _step(records).tx_hash == second
    chain.mine_only(first)
    assert sender.run([_want(state)]).settled
    assert _step(records).tx_hash == first and state == ["a"]


def test_a_cancelled_transaction_does_nothing_and_parks_its_step(
    chain: FakeChain, records: Records, state: list[str]
) -> None:
    chain.mining = False
    sender = _sender(chain, records)
    sender.run([_want(state)])
    empty = sender.cancel(_step(records), KEYS.operator)
    chain.mine()
    assert state == [] and [tx.nonce for tx in chain.sent] == [0, 0]
    assert _step(records).status == "failed" and empty in (_step(records).error or "")
