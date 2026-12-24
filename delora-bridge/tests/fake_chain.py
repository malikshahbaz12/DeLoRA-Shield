"""A chain in memory that answers what the sender and the indexer ask (``ChainClient``). Its node can
fall silent, forget a transaction or take blocks back, as real ones do.

A contract call is a function without arguments here; the block that holds the transaction calls it.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from delora_bridge.chain_client import (
    ChainDownError,
    Deployment,
    Fee,
    Log,
    NodeError,
    Receipt,
    Signed,
    Waiting,
)
from delora_bridge.keys import service_keys
from delora_bridge.settings import BridgeSettings

T0 = 1_800_000_000
#: Anvil's public accounts, whatever the environment of the person who runs the tests says
KEYS = service_keys(BridgeSettings.model_construct())

DEPLOYMENT = Deployment(
    chain_id=31337,
    genesis_hash="0x" + "11" * 32,
    contracts={
        "DeLoRAToken": f"0x{0xA1:040x}",
        "RoundCoordinator": f"0x{0xA2:040x}",
        "SlashingEngine": f"0x{0xA3:040x}",
        "StakingVault": f"0x{0xA4:040x}",
    },
    roles={
        "operator": f"0x{0xB1:040x}",
        "reporter": f"0x{0xB2:040x}",
        "arbiter": f"0x{0xB3:040x}",
        "parameter_owner": f"0x{0xB1:040x}",
    },
    parameters={
        "minimum_stake_wei": str(100 * 10**18),
        "max_participants": 64,
        "report_window_s": 3600,
        "dispute_window_s": 3600,
        "appeal_window_s": 3600,
    },
    first_block=0,
)


def digest(*parts: object) -> str:
    return "0x" + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


@dataclass(frozen=True)
class Tx:
    sender: str
    nonce: int
    fee: Fee
    act: Callable[[], None]


class FakeChain:
    def __init__(self) -> None:
        #: like Anvil: every transaction gets a block of its own at once
        self.mining = True
        #: "all": the node answers nothing; "before", "after": it falls silent just before or just
        #: after it took a transaction
        self.silent = ""
        self.refusal: Exception | None = None
        self.reverts = False
        #: what was sent, in order
        self.sent: list[Tx] = []
        #: how often a contract was asked what it would do
        self.simulated = 0
        #: the ranges of blocks that were asked for
        self.asked: list[tuple[int, int]] = []
        self.pool: dict[str, Tx] = {}
        self._signed: dict[str, Tx] = {}
        self._receipts: dict[str, Receipt] = {}
        self._used: dict[str, int] = defaultdict(int)
        self._fork = 0
        self._blocks: list[tuple[str, list[Log]]] = [(digest("genesis"), [])]

    # ------------------------------------------------------------- what the bridge asks
    def _answer(self) -> None:
        if self.silent == "all":
            raise ChainDownError("http://node does not answer (ConnectionError)")

    def head(self) -> int:
        self._answer()
        return len(self._blocks) - 1

    def block(self, number: int) -> tuple[str, int]:
        self._answer()
        if number >= len(self._blocks):
            return "", 0
        return self._blocks[number][0], T0 + number

    def events(self, first: int, last: int) -> list[Log]:
        self._answer()
        self.asked.append((first, last))
        return [e for _, logs in self._blocks[first : last + 1] for e in logs]

    def receipt(self, tx_hash: str) -> Receipt | None:
        self._answer()
        return self._receipts.get(tx_hash)

    def knows(self, tx_hash: str) -> bool:
        return tx_hash in self.pool or tx_hash in self._receipts

    def why(self, _tx_hash: str) -> str:
        return "refused by the contract (no reason given)"

    def mined_nonce(self, address: str) -> int:
        return self._used[address]

    def next_nonce(self, address: str) -> int:
        waiting = [tx.nonce + 1 for tx in self.pool.values() if tx.sender == address]
        return max([self._used[address], *waiting])

    def fee(self) -> Fee:
        return Fee(max_wei=100, tip_wei=10)

    def simulate(self, _function: Any, _sender: str) -> None:
        self._answer()
        self.simulated += 1
        if self.refusal is not None:
            raise self.refusal

    def sign(
        self,
        account: Any,
        nonce: int,
        fee: Fee,
        *,
        function: Callable[[], None] | None = None,
        to: str | None = None,
        value: int = 0,
    ) -> Signed:
        assert (function is None) != (to is None), (function, to, value)
        return self._sign(Tx(account.address, nonce, fee, function or (lambda: None)))

    def sign_again(self, _account: Any, tx: Waiting, fee: Fee) -> Signed:
        old = self._signed[tx.data.decode()]
        return self._sign(Tx(old.sender, old.nonce, fee, old.act))

    def _sign(self, tx: Tx) -> Signed:
        tx_hash = digest(tx.sender, tx.nonce, tx.fee, id(tx.act))
        self._signed[tx_hash] = tx
        return Signed(tx_hash, tx_hash.encode(), tx.nonce, tx.fee.max_wei)

    def waiting(self, tx_hash: str) -> Waiting:
        if tx_hash not in self.pool:
            raise NodeError("the transaction is in a block already")
        tx = self.pool[tx_hash]
        return Waiting("0x", 0, tx_hash.encode(), 21_000, tx.nonce, tx.fee)

    def broadcast(self, signed: Signed) -> None:
        if self.silent in ("all", "before"):
            raise ChainDownError("http://node does not answer (ConnectionError)")
        tx = self._signed[signed.tx_hash]
        if tx.nonce < self._used[tx.sender]:
            raise NodeError("nonce too low")
        for other_hash, other in list(self.pool.items()):
            if (other.sender, other.nonce) == (tx.sender, tx.nonce):
                if tx.fee.max_wei < other.fee.max_wei * 1.1 or tx.fee.tip_wei < 1.1 * (
                    other.fee.tip_wei
                ):
                    raise NodeError("replacement transaction underpriced")
                del self.pool[other_hash]
        self.sent.append(tx)
        self.pool[signed.tx_hash] = tx
        if self.mining:
            self.mine()
        if self.silent == "after":
            raise ChainDownError("http://node does not answer (ReadTimeout)")

    # ------------------------------------------------------------- what happens on the chain
    def mine(self) -> None:
        """A block with everything that waits; an empty one when nothing does."""
        number = self._add([])
        for tx_hash, tx in sorted(self.pool.items(), key=lambda item: item[1].nonce):
            self._receipts[tx_hash] = Receipt(not self.reverts, number, 21_000, [])
            self._used[tx.sender] = tx.nonce + 1
            if not self.reverts:
                tx.act()
        self.pool.clear()

    def mine_only(self, tx_hash: str) -> None:
        """A block with this one, also when another one had taken its place in the queue."""
        self.pool = {tx_hash: self._signed[tx_hash]}
        self.mine()

    def emit(self, contract: str, name: str, **args: Any) -> int:
        """A block with one event. Returns the block's number."""
        number = len(self._blocks)
        plain = {k: str(v) if type(v) is int else v for k, v in args.items()}
        log = Log(contract, name, plain, number, "", T0 + number, digest("tx", number), 0)
        return self._add([log])

    def _add(self, logs: list[Log]) -> int:
        number = len(self._blocks)
        block_hash = digest("block", number, self._fork)
        placed = [Log(**{**vars(e), "block_hash": block_hash}) for e in logs]
        self._blocks.append((block_hash, placed))
        return number

    def take_back(self, number: int) -> None:
        """Remove this block and all after it, with their transactions."""
        self._fork += 1
        del self._blocks[number:]
        for tx_hash, receipt in list(self._receipts.items()):
            if receipt.block_number >= number:
                del self._receipts[tx_hash]
                tx = self._signed[tx_hash]
                self._used[tx.sender] = min(self._used[tx.sender], tx.nonce)

    def use_number(self, address: str) -> None:
        """Somebody with the same key sends something else, and the node drops what waited."""
        self._used[address] += 1
        self.pool.clear()
