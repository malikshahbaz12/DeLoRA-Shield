"""Sending: one transaction per step, and never the same one twice.

For every step the bridge owes, in this order:

1. Look for the transaction that was sent last. Its hash is written to ``chain_steps`` *before* it
   goes out, so a bridge that was killed in between knows what to look for.
2. Read from the chain whether the step is done. That is the truth; the database is the memory.
3. Ask the contract what it would do (``eth_call`` on the next block). A refusal costs no fee.
4. Sign with the signer's next number, write the hash down, send, wait for the confirmations.

A step that fails is tried again after a growing pause, and parked after ``MAX_ATTEMPTS``: a person
looks at it (docs/ops/BRIDGE_RUNBOOK.md) and says `delora-bridge retry`.
"""

from __future__ import annotations

import datetime as dt
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from eth_account.signers.local import LocalAccount

from delora_api.db import utcnow
from delora_api.db.models import ChainStep
from delora_bridge.chain_client import ChainClient, NodeError, Receipt, RefusedError, Signed
from delora_bridge.records import Records, StepKey
from delora_bridge.settings import LOCAL_CHAIN, BridgeSettings
from delora_common.logging_utils import get_logger

log = get_logger("bridge.sender")

#: The contract's clock is a moment behind ours: come back, it is not a failure.
TOO_EARLY = {"WindowStillOpen", "DisputeWindowStillActive", "AppealWindowStillActive"}
#: No later attempt can succeed.
TOO_LATE = {
    "WindowExpired",
    "DisputeWindowClosed",
    "AppealWindowClosed",
    "BlacklistedNode",
    "RoundFull",
}
#: How long one batch is waited for before the bridge looks at the rest of its work again.
PATIENCE_S = 20.0
MAX_BACKOFF_S = 300.0
#: Behind one address there may be several nodes, not all equally up to date. A transaction that
#: one of them does not know is given this long before it counts as lost.
LOST_AFTER_S = 30.0


@dataclass(frozen=True)
class Want:
    """A step that shall be done: a contract call, or a payment of ``value`` to ``to``."""

    key: StepKey
    account: LocalAccount
    #: whether the chain shows it as done, however that came about
    done: Callable[[], bool]
    function: Any = None
    to: str | None = None
    value: int = 0


class State(Enum):
    DONE = "done"
    SENT = "sent"
    READY = "ready"
    LATER = "later"
    PARKED = "parked"


@dataclass
class Batch:
    """What became of the steps that were asked for."""

    waiting: list[StepKey] = field(default_factory=list)
    parked: dict[StepKey, str] = field(default_factory=dict)

    @property
    def settled(self) -> bool:
        """Nothing is open any more: every step is done or parked."""
        return not self.waiting


class Sender:
    def __init__(
        self,
        client: ChainClient,
        records: Records,
        settings: BridgeSettings,
        stop: threading.Event | None = None,
        moved: Callable[[], None] = lambda: None,
        account_of: Callable[[ChainStep], LocalAccount | None] = lambda _row: None,
    ) -> None:
        self.client = client
        self.records = records
        self.settings = settings
        self.stop = stop or threading.Event()
        #: called after transactions were mined, so that the events are read soon
        self.moved = moved
        #: the key of a step's signer
        self.account_of = account_of
        local = settings.CHAIN_ID == LOCAL_CHAIN
        self.every_s = 0.05 if local else 1.0
        self.lost_after_s = 0.0 if local else LOST_AFTER_S
        #: next free number per signer, ahead of a node that is slow to count what it was sent
        self._numbers: dict[str, int] = {}

    # ------------------------------------------------------------- a batch
    def run(self, wants: list[Want]) -> Batch:
        """Send what is not done yet, all together, and wait for it (at most ``PATIENCE_S``)."""
        batch = Batch()
        open_: list[Want] = []
        for want in wants:
            if self.stop.is_set():
                batch.waiting.append(want.key)
                continue
            self._sort(want, self._advance(want), batch, open_)
        if open_:
            self._wait_for(open_, batch)
            self.moved()
        return batch

    def _wait_for(self, open_: list[Want], batch: Batch) -> None:
        waited = 0.0
        while open_ and waited < PATIENCE_S and not self.stop.is_set():
            still: list[Want] = []
            for want in open_:
                state = self._look(want, self.records.step(want.key))
                self._sort(want, State.LATER if state is State.READY else state, batch, still)
            open_ = still
            if open_:
                self.stop.wait(self.every_s)
                waited += self.every_s
        batch.waiting += [w.key for w in open_]

    def _sort(self, want: Want, state: State, batch: Batch, open_: list[Want]) -> None:
        if state is State.SENT:
            open_.append(want)
        elif state is State.LATER:
            batch.waiting.append(want.key)
        elif state is State.PARKED:
            batch.parked[want.key] = self.records.step(want.key).error or "failed"

    # ------------------------------------------------------------- one step
    def _advance(self, want: Want) -> State:
        row = self.records.step(want.key)
        state = self._look(want, row)
        return self._send(want, row) if state is State.READY else state

    def _look(self, want: Want, row: ChainStep) -> State:
        """Where a step stands, by the chain. Changes only the step's line, sends nothing but a
        higher fee for a transaction that waits too long."""
        if row.status == "failed":
            return State.PARKED
        if row.tx_hash and row.status in ("sent", "confirmed"):
            state = self._transaction(row)
            if state is not None:
                return state
        if want.done():
            self.records.update_step(row, status="confirmed", error=None, next_try_utc=None)
            return State.DONE
        if row.next_try_utc is not None and row.next_try_utc > utcnow():
            return State.LATER
        return State.READY

    def _transaction(self, row: ChainStep) -> State | None:
        """Where the step's last transaction stands; None when it is of no more use."""
        assert row.tx_hash is not None
        found = self._receipt(row)
        if found is not None:
            tx_hash, receipt = found
            if not receipt.ok:
                return self._failed(row, f"transaction refused: {self.client.why(tx_hash)}")
            depth = self.client.head() - receipt.block_number + 1
            if depth < self.settings.confirmations:
                return State.SENT
            if row.status != "confirmed":
                self.records.update_step(
                    row,
                    status="confirmed",
                    tx_hash=tx_hash,
                    block_number=receipt.block_number,
                    gas_used=receipt.gas_used,
                    error=None,
                    next_try_utc=None,
                )
            return State.DONE
        if row.status == "confirmed":
            log.warning("the chain took a confirmed step back", extra={"step": str(_key(row))})
            self.records.update_step(row, status="sent", block_number=None, gas_used=None)
        age = (utcnow() - row.sent_utc).total_seconds() if row.sent_utc else float("inf")
        if any(self.client.knows(h) for h in (row.tx_hash, *(row.earlier_tx or []))):
            if age > self.settings.REPLACE_AFTER_S:
                self._speed_up(row)
            return State.SENT
        if age < self.lost_after_s:
            return State.SENT
        assert row.signer is not None and row.nonce is not None
        if self.client.mined_nonce(row.signer) > row.nonce:
            # Another transaction took its number, so this one can never be mined.
            self.records.update_step(row, status="pending", tx_hash=None, nonce=None)
        return None  # never sent, or forgotten by the node: sent again, with the same number

    def _receipt(self, row: ChainStep) -> tuple[str, Receipt] | None:
        for tx_hash in (row.tx_hash, *reversed(row.earlier_tx or [])):
            if tx_hash and (receipt := self.client.receipt(tx_hash)) is not None:
                return tx_hash, receipt
        return None

    def _send(self, want: Want, row: ChainStep) -> State:
        address = want.account.address
        try:
            if want.function is not None:
                self.client.simulate(want.function, address)
            again = row.tx_hash is not None and row.nonce is not None
            nonce = row.nonce if again and row.nonce is not None else self._number(address)
            signed = self.client.sign(
                want.account,
                nonce,
                self.client.fee(),
                function=want.function,
                to=want.to,
                value=want.value,
            )
        except RefusedError as exc:
            if exc.name in TOO_EARLY:
                return State.LATER
            return self._failed(row, str(exc), final=exc.name in TOO_LATE)
        except NodeError as exc:
            return self._failed(row, str(exc))
        self._write_down(row, address, signed)
        try:
            self.client.broadcast(signed)
        except NodeError as exc:
            text = str(exc).lower()
            if "already" not in text:  # the node has it already: that is what we want
                self._numbers.pop(address, None)
                return self._failed(row, str(exc))
        self._numbers[address] = nonce + 1
        log.info(
            "sent",
            extra={
                "step": want.key.step,
                "run_id": want.key.run_id,
                "round": want.key.round_id or None,
                "client": want.key.client_id or None,
                "tx": signed.tx_hash,
                "nonce": nonce,
            },
        )
        return State.SENT

    def _write_down(self, row: ChainStep, signer: str, signed: Signed) -> None:
        self.records.update_step(
            row,
            status="sent",
            signer=signer,
            nonce=signed.nonce,
            tx_hash=signed.tx_hash,
            max_fee_wei=signed.max_fee_wei,
            sent_utc=utcnow(),
            error=None,
            next_try_utc=None,
        )

    def _number(self, address: str) -> int:
        return max(self.client.next_nonce(address), self._numbers.get(address, 0))

    def _failed(self, row: ChainStep, error: str, *, final: bool = False) -> State:
        attempts = row.attempts + 1
        park = final or attempts >= self.settings.MAX_ATTEMPTS
        pause = min(MAX_BACKOFF_S, self.settings.BACKOFF_S * 2 ** (attempts - 1))
        self.records.update_step(
            row,
            status="failed" if park else "pending",
            attempts=attempts,
            error=error,
            tx_hash=None,
            nonce=None,
            earlier_tx=[],
            next_try_utc=None if park else utcnow() + dt.timedelta(seconds=pause),
        )
        fields = {"step": str(_key(row)), "error": error, "attempts": attempts}
        if park:
            log.error("step parked", extra=fields)
            return State.PARKED
        log.warning("step failed, will be tried again", extra={**fields, "in_s": pause})
        return State.LATER

    # ------------------------------------------------------------- a transaction that waits
    def _speed_up(self, row: ChainStep) -> None:
        """Send the same transaction with the same number and a higher fee (one of them is mined,
        never both)."""
        account = self.account_of(row)
        if account is None:
            return
        try:
            self.replace(row, account)
        except (NodeError, RefusedError) as exc:
            log.warning("higher fee not taken", extra={"step": str(_key(row)), "error": str(exc)})
            self.records.update_step(row, sent_utc=utcnow())  # look again after the same time

    def replace(self, row: ChainStep, account: LocalAccount) -> str:
        """Raise the fee of a waiting transaction. Returns the new hash."""
        assert row.tx_hash is not None and row.nonce is not None
        old = row.tx_hash
        waiting = self.client.waiting(old)
        signed = self.client.sign_again(account, waiting, self.client.fee().over(waiting.fee))
        self.records.update_step(
            row,
            tx_hash=signed.tx_hash,
            earlier_tx=[*(row.earlier_tx or []), old],
            max_fee_wei=signed.max_fee_wei,
            sent_utc=utcnow(),
        )
        self.client.broadcast(signed)
        log.info("fee raised", extra={"step": str(_key(row)), "tx": signed.tx_hash, "was": old})
        return signed.tx_hash

    def cancel(self, row: ChainStep, account: LocalAccount) -> str:
        """Put an empty transaction in the place of a waiting one. The step is parked."""
        assert row.tx_hash is not None and row.nonce is not None
        waiting = self.client.waiting(row.tx_hash)
        fee = self.client.fee().over(waiting.fee)
        signed = self.client.sign(account, waiting.nonce, fee, to=account.address, value=0)
        self.client.broadcast(signed)
        self.records.update_step(
            row,
            status="failed",
            error=f"cancelled by hand with {signed.tx_hash}",
            tx_hash=None,
            nonce=None,
            earlier_tx=[],
        )
        return signed.tx_hash


def _key(row: ChainStep) -> StepKey:
    return StepKey(row.run_id, row.round_id, row.step, row.client_id)
