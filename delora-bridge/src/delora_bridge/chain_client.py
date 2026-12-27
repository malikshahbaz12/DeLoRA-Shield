"""The chain as the bridge sees it: one node over JSON-RPC (Web3.py), and the contracts on it.

Three things can go wrong, and the rest of the bridge tells them apart by these errors:

* ``ChainDownError``: the node does not answer. Nothing is known about what was sent last.
* ``NodeError``: the node answered that it does not take the request (a used nonce, no money).
* ``RefusedError``: a contract said no; ``error`` names its reason.

The address of the node may hold a provider's key, so every message goes through ``clean``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import requests
from eth_account.signers.local import LocalAccount
from eth_utils.address import to_checksum_address
from hexbytes import HexBytes
from web3 import Web3
from web3.exceptions import (
    BlockNotFound,
    ContractCustomError,
    ContractLogicError,
    TransactionNotFound,
    Web3Exception,
    Web3RPCError,
)

from delora_bridge import abi
from delora_bridge.abi import ContractError
from delora_bridge.settings import LOCAL_CHAIN, BridgeSettings, ConfigError

TIMEOUT_S = 15.0
#: Room above the estimate: the state may change between the estimate and the block.
GAS_MARGIN = 1.25
#: Events of these contracts are kept. The token's own transfers say nothing the vault does not.
WATCHED = (abi.VAULT, abi.COORDINATOR, abi.ENGINE, abi.SEALS)


class ChainDownError(RuntimeError):
    """The node does not answer."""


class NodeError(RuntimeError):
    """The node answered with an error that is not a contract's."""


class ChainReplacedError(RuntimeError):
    """Another chain answers at the same address: a local chain was started again."""


class RefusedError(RuntimeError):
    """A contract refused the call."""

    def __init__(self, error: ContractError | None, text: str) -> None:
        super().__init__(str(error) if error else text)
        self.error = error

    @property
    def name(self) -> str:
        return self.error.name if self.error else ""


@dataclass(frozen=True)
class Council:
    """Validators of whom ``needed`` must sign a report."""

    address: str
    members: frozenset[str]
    needed: int


@dataclass(frozen=True)
class Deployment:
    """The contracts the bridge works with. Roles and parameters are read from the contracts."""

    chain_id: int
    genesis_hash: str
    contracts: dict[str, str]
    roles: dict[str, str]
    parameters: dict[str, Any]
    first_block: int
    council: Council | None = None

    @property
    def id(self) -> str:
        """The same for the same contracts on the same chain, and different for a local chain that
        was started again: its first block has another time."""
        parts = f"{self.chain_id}|{self.genesis_hash}|{self.contracts[abi.COORDINATOR].lower()}"
        return hashlib.sha256(parts.encode()).hexdigest()[:32]

    @property
    def minimum_stake(self) -> int:
        return int(self.parameters["minimum_stake_wei"])


@dataclass(frozen=True)
class Fee:
    max_wei: int
    tip_wei: int

    def over(self, old: Fee) -> Fee:
        """A fee that a node takes in place of ``old``: nodes ask for 10% more on both parts."""
        tip = max(self.tip_wei, old.tip_wei * 5 // 4 + 1)
        return Fee(max(self.max_wei, old.max_wei * 5 // 4 + 1, tip), tip)


@dataclass(frozen=True)
class Receipt:
    ok: bool
    block_number: int
    gas_used: int
    logs: list[Any]


@dataclass(frozen=True)
class Log:
    contract: str
    name: str
    #: JSON-ready: numbers as text, bytes as 0x..
    args: dict[str, Any]
    block_number: int
    block_hash: str
    block_time: int
    tx_hash: str
    log_index: int


@dataclass(frozen=True)
class Waiting:
    """A transaction that the node has and that is in no block yet."""

    to: str
    value: int
    data: bytes
    gas: int
    nonce: int
    fee: Fee


@dataclass(frozen=True)
class Signed:
    tx_hash: str
    raw: bytes
    nonce: int
    max_fee_wei: int


def _plain(value: Any) -> Any:
    if isinstance(value, bool | str):
        return value
    if isinstance(value, int):
        return str(value)
    if isinstance(value, bytes):
        return "0x" + value.hex()
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    return str(value)


def _hex(value: bytes) -> str:
    return "0x" + bytes(value).hex()


class ChainClient:
    """One node. ``connect`` must succeed before anything else is asked."""

    def __init__(self, settings: BridgeSettings) -> None:
        self.settings = settings
        self.url = settings.RPC_URL.get_secret_value()
        self.w3 = Web3(
            Web3.HTTPProvider(
                self.url,
                request_kwargs={"timeout": TIMEOUT_S},
                exception_retry_configuration=None,  # the bridge has its own way to wait and retry
            )
        )
        self.deployment: Deployment | None = None
        self.contracts: dict[str, Any] = {}
        self._events: dict[str, dict[bytes, str]] = {}

    # ------------------------------------------------------------- errors
    def clean(self, text: str) -> str:
        """``text`` without the parts of the node's address that may hold a key."""
        url = urlsplit(self.url)
        text = text.replace(self.url, self.settings.rpc_host)
        segments = [s for s in url.path.split("/") if len(s) > 8]
        for part in (url.query, url.password, url.username, url.path.strip("/"), *segments):
            if part:
                text = text.replace(part, "…")
        return " ".join(text.split())[:500]

    @contextmanager
    def _talk(self) -> Iterator[None]:
        try:
            yield
        except (TransactionNotFound, BlockNotFound):
            raise
        except ContractCustomError as exc:
            data = exc.data if isinstance(exc.data, str) else ""
            error = abi.decode_error(data)
            raise RefusedError(error, self.clean(f"unknown error {data[:10]}")) from None
        except ContractLogicError as exc:
            raise RefusedError(None, self.clean(str(exc.message or exc))) from None
        except Web3RPCError as exc:
            raise NodeError(self.clean(_rpc_message(exc))) from None
        except (requests.RequestException, OSError) as exc:
            slow = isinstance(exc, requests.Timeout)
            why = f"nothing within {TIMEOUT_S:.0f} s" if slow else type(exc).__name__
            raise ChainDownError(f"{self.settings.rpc_host} does not answer ({why})") from None
        except (Web3Exception, ValueError) as exc:
            raise NodeError(self.clean(f"{type(exc).__name__}: {exc}")) from None

    # ------------------------------------------------------------- the deployment
    def connect(self) -> Deployment:
        """Check that this is the right chain and that the contracts are on it."""
        file = self.settings.deployment_file()
        with self._talk():
            chain_id = int(self.w3.eth.chain_id)
            genesis = _hex(self.w3.eth.get_block(0)["hash"])
        if chain_id != self.settings.CHAIN_ID:
            raise ConfigError(
                f"{self.settings.rpc_host} is chain {chain_id}, but DELORA_BRIDGE_CHAIN_ID is"
                f" {self.settings.CHAIN_ID}"
            )
        try:
            document = json.loads(file.read_text(encoding="utf-8"))
            named = document["contracts"]
            names = [*abi.CONTRACTS, *([abi.SEALS] if abi.SEALS in named else [])]
            addresses = {n: to_checksum_address(named[n]) for n in names}
            first_block = int(document.get("blockNumber", 0))
            written_for = int(document["chainId"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ConfigError(
                f"{file} does not hold the contracts' addresses ({type(exc).__name__}): put the"
                " contracts on the chain first (docs/architecture/CONTRACTS.md)"
            ) from None
        if written_for != chain_id:
            raise ConfigError(f"{file} was written for chain {written_for}, this is {chain_id}")
        with self._talk():
            for name, address in addresses.items():
                if not self.w3.eth.get_code(address):
                    raise ConfigError(
                        f"there is no {name} at {address}: {file} belongs to another chain, or to a"
                        " local one that was started again"
                    )
        self.contracts = {
            n: self.w3.eth.contract(address=addresses[n], abi=abi.interface(n)) for n in addresses
        }
        self._events = {n: _topics(n) for n in WATCHED if n in addresses}
        self._check_seals()
        vault, coordinator = self.contracts[abi.VAULT], self.contracts[abi.COORDINATOR]
        engine = self.contracts[abi.ENGINE]
        ask = self.call
        reporter = to_checksum_address(str(ask(engine.functions.authorizedReporter())))
        council = self._council(reporter)
        self.deployment = Deployment(
            chain_id=chain_id,
            genesis_hash=genesis,
            contracts=dict(addresses),
            roles={
                "operator": str(ask(coordinator.functions.owner())),
                "reporter": reporter,
                "arbiter": str(ask(engine.functions.arbiter())),
                "parameter_owner": str(ask(engine.functions.owner())),
            },
            parameters={
                "minimum_stake_wei": str(ask(vault.functions.minimumStake())),
                "max_participants": int(ask(coordinator.functions.maxParticipants())),
                "report_window_s": int(ask(coordinator.functions.reportWindow())),
                "dispute_window_s": int(ask(engine.functions.disputeWindow())),
                "appeal_window_s": int(ask(engine.functions.appealWindow())),
            },
            first_block=first_block,
            council=council,
        )
        return self.deployment

    def _council(self, reporter: str) -> Council | None:
        """The validators behind the reporter, when it is a contract (ADR-026)."""
        with self._talk():
            if not self.w3.eth.get_code(to_checksum_address(reporter)):
                return None
        contract = self.w3.eth.contract(
            address=to_checksum_address(reporter), abi=abi.interface(abi.COUNCIL)
        )
        self.contracts[abi.COUNCIL] = contract
        try:
            members = self.call(contract.functions.validators())
            needed = int(self.call(contract.functions.threshold()))
        except (NodeError, RefusedError, ValueError):
            raise ConfigError(f"the reporter {reporter} is a contract, but no council") from None
        return Council(reporter, frozenset(map(to_checksum_address, members)), needed)

    @property
    def council(self) -> Any:
        return self.contracts[abi.COUNCIL].functions

    def _check_seals(self) -> None:
        """The seals must be those of these rounds (ADR-028): each deployment has its own."""
        contract = self.contracts.get(abi.SEALS)
        if contract is None:
            return
        try:
            of = str(self.call(contract.functions.coordinator()))
        except (NodeError, RefusedError):
            raise ConfigError(f"{contract.address} is no {abi.SEALS} contract") from None
        if of != self.contracts[abi.COORDINATOR].address:
            raise ConfigError(f"the {abi.SEALS} at {contract.address} belong to other rounds")

    @property
    def seals(self) -> Any:
        return self.contracts[abi.SEALS].functions

    def check_same_chain(self) -> None:
        """A local chain that was started again answers at the same address with the same number."""
        assert self.deployment is not None
        with self._talk():
            genesis = _hex(self.w3.eth.get_block(0)["hash"])
        if genesis != self.deployment.genesis_hash:
            raise ChainReplacedError("the chain was started again")

    @property
    def vault(self) -> Any:
        return self.contracts[abi.VAULT].functions

    @property
    def coordinator(self) -> Any:
        return self.contracts[abi.COORDINATOR].functions

    @property
    def engine(self) -> Any:
        return self.contracts[abi.ENGINE].functions

    @property
    def token(self) -> Any:
        return self.contracts[abi.TOKEN].functions

    # ------------------------------------------------------------- questions
    def call(self, function: Any) -> Any:
        with self._talk():
            return function.call()

    def head(self) -> int:
        with self._talk():
            return int(self.w3.eth.block_number)

    def block(self, number: int) -> tuple[str, int]:
        """(hash, time) of a block; an empty hash for one that is not there."""
        with self._talk():
            try:
                found = self.w3.eth.get_block(number)
            except BlockNotFound:
                return "", 0
        return _hex(found["hash"]), int(found["timestamp"])

    def now(self) -> int:
        """The time the next block would have: what a contract compares its deadlines with. A
        local chain makes no block until something is sent, so its last one can be old."""
        with self._talk():
            latest = int(self.w3.eth.get_block("latest")["timestamp"])
            try:
                return max(latest, int(self.w3.eth.get_block("pending")["timestamp"]))
            except (BlockNotFound, Web3RPCError, KeyError, TypeError):
                return latest  # some providers do not show the next block

    def balance(self, address: str) -> int:
        with self._talk():
            return int(self.w3.eth.get_balance(to_checksum_address(address)))

    def next_nonce(self, address: str) -> int:
        """The first number not used by a transaction that is mined or waiting."""
        with self._talk():
            return int(self.w3.eth.get_transaction_count(to_checksum_address(address), "pending"))

    def mined_nonce(self, address: str) -> int:
        """The first number not used by a mined transaction."""
        with self._talk():
            return int(self.w3.eth.get_transaction_count(to_checksum_address(address), "latest"))

    def fee(self) -> Fee:
        with self._talk():
            base = int(self.w3.eth.get_block("latest").get("baseFeePerGas") or 0)
            tip = int(self.w3.eth.max_priority_fee)
        return Fee(max_wei=2 * base + tip, tip_wei=tip)

    def receipt(self, tx_hash: str) -> Receipt | None:
        with self._talk():
            try:
                r = self.w3.eth.get_transaction_receipt(HexBytes(tx_hash))
            except TransactionNotFound:
                return None
        return Receipt(
            ok=r["status"] == 1,
            block_number=int(r["blockNumber"]),
            gas_used=int(r["gasUsed"]),
            logs=list(r["logs"]),
        )

    def knows(self, tx_hash: str) -> bool:
        """Whether the node has the transaction, mined or waiting."""
        with self._talk():
            try:
                self.w3.eth.get_transaction(HexBytes(tx_hash))
            except TransactionNotFound:
                return False
        return True

    def why(self, tx_hash: str) -> str:
        """Why a mined transaction failed, as far as the node can still tell."""
        with self._talk():
            try:
                tx = self.w3.eth.get_transaction(HexBytes(tx_hash))
            except TransactionNotFound:
                return "refused"
        again: Any = {"from": tx["from"], "to": tx["to"], "value": tx["value"], "data": tx["input"]}
        try:
            with self._talk():
                self.w3.eth.call(again, int(tx["blockNumber"]))
        except (RefusedError, NodeError) as exc:
            return str(exc)
        return "refused by the contract (no reason given)"

    # ------------------------------------------------------------- sending
    def simulate(self, function: Any, sender: str) -> None:
        """Ask what the call would do in the next block, without sending it."""
        with self._talk():
            function.call({"from": sender}, block_identifier="pending")

    def sign(
        self,
        account: LocalAccount,
        nonce: int,
        fee: Fee,
        *,
        function: Any = None,
        to: str | None = None,
        value: int = 0,
    ) -> Signed:
        """A signed call of ``function``, or a plain payment of ``value`` to ``to``."""
        common: dict[str, Any] = {
            "from": account.address,
            "nonce": nonce,
            "maxFeePerGas": fee.max_wei,
            "maxPriorityFeePerGas": fee.tip_wei,
            "chainId": self.settings.CHAIN_ID,
            "value": value,
        }
        with self._talk():
            if function is not None:
                gas = function.estimate_gas({"from": account.address}, block_identifier="pending")
                tx = function.build_transaction({**common, "gas": int(gas * GAS_MARGIN)})
            else:
                assert to is not None
                tx = {**common, "to": to_checksum_address(to)}
                tx["gas"] = int(self.w3.eth.estimate_gas(tx) * GAS_MARGIN)  # type: ignore[arg-type]
        tx.pop("from", None)
        signed = account.sign_transaction(tx)
        return Signed(_hex(signed.hash), bytes(signed.raw_transaction), nonce, fee.max_wei)

    def waiting(self, tx_hash: str) -> Waiting:
        """A transaction that is not in a block yet; ``NodeError`` when it is, or is unknown."""
        with self._talk():
            try:
                tx = self.w3.eth.get_transaction(HexBytes(tx_hash))
            except TransactionNotFound:
                raise NodeError("the node does not know the transaction") from None
        if tx.get("blockNumber") is not None:
            raise NodeError("the transaction is in a block already")
        return Waiting(
            to=str(tx["to"]),
            value=int(tx["value"]),
            data=bytes(tx["input"]),
            gas=int(tx["gas"]),
            nonce=int(tx["nonce"]),
            fee=Fee(int(tx["maxFeePerGas"]), int(tx["maxPriorityFeePerGas"])),
        )

    def sign_again(self, account: LocalAccount, tx: Waiting, fee: Fee) -> Signed:
        """The same transaction with the same number and another fee."""
        signed = account.sign_transaction(
            {
                "to": to_checksum_address(tx.to),
                "value": tx.value,
                "data": tx.data,
                "gas": tx.gas,
                "nonce": tx.nonce,
                "chainId": self.settings.CHAIN_ID,
                "maxFeePerGas": fee.max_wei,
                "maxPriorityFeePerGas": fee.tip_wei,
            }
        )
        return Signed(_hex(signed.hash), bytes(signed.raw_transaction), tx.nonce, fee.max_wei)

    def broadcast(self, signed: Signed) -> None:
        with self._talk():
            self.w3.eth.send_raw_transaction(signed.raw)

    # ------------------------------------------------------------- events
    def events(self, first: int, last: int) -> list[Log]:
        """The contracts' events in these blocks, in order."""
        addresses = {self.contracts[n].address: n for n in self._events}
        with self._talk():
            found = self.w3.eth.get_logs(
                {"fromBlock": first, "toBlock": last, "address": list(addresses)}
            )
        times: dict[int, int] = {}
        out: list[Log] = []
        for item in found:
            contract = addresses[item["address"]]
            name = self._events[contract].get(bytes(item["topics"][0]) if item["topics"] else b"")
            if name is None or item.get("removed"):
                continue
            number = int(item["blockNumber"])
            if number not in times:
                times[number] = self.block(number)[1]
            with self._talk():
                decoded = self.contracts[contract].events[name]().process_log(item)
            out.append(
                Log(
                    contract=contract,
                    name=name,
                    args={k: _plain(v) for k, v in decoded["args"].items()},
                    block_number=number,
                    block_hash=_hex(item["blockHash"]),
                    block_time=times[number],
                    tx_hash=_hex(item["transactionHash"]),
                    log_index=int(item["logIndex"]),
                )
            )
        return sorted(out, key=lambda e: (e.block_number, e.log_index))

    # ------------------------------------------------------------- a local chain's clock
    def move_clock(self, to: int) -> None:
        """Move a local chain's clock to ``to`` (chain time) and make a block there."""
        if self.settings.CHAIN_ID != LOCAL_CHAIN:
            raise ConfigError("only a local chain's clock can be moved")
        seconds = max(0, to - self.now())
        self._local("evm_increaseTime", [seconds])
        self._local("evm_mine", [])

    def _local(self, method: str, params: list[Any]) -> Any:
        with self._talk():
            answer: Mapping[str, Any] = self.w3.provider.make_request(method, params)  # type: ignore[arg-type]
        if answer.get("error"):
            raise NodeError(self.clean(f"{method}: {answer['error']}"))
        return answer.get("result")


def _topics(contract: str) -> dict[bytes, str]:
    """First topic -> name, for every event of a contract."""
    out: dict[bytes, str] = {}
    for item in abi.interface(contract):
        if item["type"] == "event":
            types = ",".join(str(i["type"]) for i in item["inputs"])
            out[bytes(Web3.keccak(text=f"{item['name']}({types})"))] = str(item["name"])
    return out


def _rpc_message(exc: Web3RPCError) -> str:
    response = getattr(exc, "rpc_response", None)
    if isinstance(response, dict) and isinstance(response.get("error"), dict):
        return str(response["error"].get("message") or exc)
    return str(exc)
