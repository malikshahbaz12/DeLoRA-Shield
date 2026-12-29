"""A node's own wallet (ADR-025): the key, the stake, and the steps that only its owner may sign.

    export DELORA_WALLET_PASSPHRASE_FILE=~/.delora-wallet/passphrase
    .venv/bin/python -m delora_client.wallet new --file ~/.delora-wallet/node.json
    .venv/bin/python -m delora_client.wallet show     --file … --rpc URL --coordinator 0x…
    .venv/bin/python -m delora_client.wallet stake    --file … --rpc URL --coordinator 0x…
    .venv/bin/python -m delora_client.wallet appeal   --file … --rpc URL --coordinator 0x… --round 7 --reason "…"
    .venv/bin/python -m delora_client.wallet withdraw --file … --rpc URL --coordinator 0x…

The owner trusts one address, the RoundCoordinator's. The vault, the engine and the token are read
from it on the chain, never from the server. Only the test networks of the proposal are accepted.
The passphrase comes from the environment or a file and is never printed; the address of the RPC
provider may hold a key, so it may also be given as DELORA_NODE_RPC_URL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delora_common.node_wallet import STAKE_CHAINS, wallet_message
from delora_common.recursion import keep_recursion_guard

keep_recursion_guard()

PASSPHRASE_ENV = "DELORA_WALLET_PASSPHRASE"
RPC_ENV = "DELORA_NODE_RPC_URL"
WAIT_S = 180.0
CONFIRMATIONS = {31337: 1}
CONFIRMATIONS_ELSEWHERE = 5
DLORA = 10**18


class WalletError(RuntimeError):
    """Something the owner has to put right; the message never holds a secret."""


class NeedsFundsError(WalletError):
    """The wallet has too little of the test token or of ETH. The operator can send some."""


def _f(name: str, inputs: str, outputs: str = "", *, view: bool = False) -> dict[str, Any]:
    """One function of an interface, from its types. A name after a type is allowed."""

    def part(text: str) -> list[dict[str, str]]:
        return [{"name": "", "type": t.strip()} for t in text.split(",") if t.strip()]

    return {
        "type": "function",
        "name": name,
        "inputs": part(inputs),
        "outputs": part(outputs),
        "stateMutability": "view" if view else "nonpayable",
    }


#: Only what a node calls. A test compares it with the interfaces the bridge was given by Foundry.
ABI: dict[str, list[dict[str, Any]]] = {
    "RoundCoordinator": [
        _f("vault", "", "address", view=True),
        _f("slashingEngine", "", "address", view=True),
        _f("rounds", "uint256", "uint256,uint256,uint256,uint8,string,string", view=True),
        _f("getParticipantStatus", "uint256,address", "uint8", view=True),
        _f("submitCommitment", "uint256,bytes32"),
        _f("revealUpdate", "uint256,bytes32,bytes32,string"),
    ],
    "StakingVault": [
        _f("stakingToken", "", "address", view=True),
        _f("minimumStake", "", "uint256", view=True),
        _f("stakedBalances", "address", "uint256", view=True),
        _f("cooldownUntil", "address", "uint256", view=True),
        _f("isSlashedAndBlacklisted", "address", "bool", view=True),
        _f("depositStake", "uint256"),
        _f("withdrawStake", "uint256"),
    ],
    "DeLoRAToken": [
        _f("balanceOf", "address", "uint256", view=True),
        _f("allowance", "address,address", "uint256", view=True),
        _f("approve", "address,uint256", "bool"),
    ],
    "SlashingEngine": [_f("appealAnomalyReport", "uint256,string")],
}
NONE, COMMITTED, REVEALED = 0, 1, 2


# ---------------------------------------------------------------- the key file


def passphrase() -> str:
    direct, file = os.environ.get(PASSPHRASE_ENV), os.environ.get(f"{PASSPHRASE_ENV}_FILE")
    if direct:
        return direct
    if not file:
        raise WalletError(f"set {PASSPHRASE_ENV}_FILE (or {PASSPHRASE_ENV})")
    try:
        text = Path(file).expanduser().read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeDecodeError) as err:
        raise WalletError(f"{PASSPHRASE_ENV}_FILE cannot be read: {type(err).__name__}") from None
    if not text:
        raise WalletError(f"{PASSPHRASE_ENV}_FILE is empty")
    return text


def _write_new(path: Path, text: str) -> None:
    """A file that only its owner can read. Never replaces one: what is in it cannot be made again."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())


def new_key(path: Path, secret: str) -> str:
    """Make a wallet. Returns its address."""
    from eth_account import Account

    path = path.expanduser().resolve()
    if any((p / ".git").exists() for p in path.parents):
        raise WalletError(f"{path} is inside a repository: choose a folder outside it")
    if len(secret.strip()) < 12:
        raise WalletError("the passphrase needs 12 characters or more")
    account = Account.create()
    try:
        _write_new(path, json.dumps(account.encrypt(secret)))
    except FileExistsError:
        raise WalletError(f"{path} exists already; nothing was changed") from None
    return str(account.address)


def open_key(path: Path, secret: str) -> Any:
    from eth_account import Account

    try:
        document = json.loads(path.expanduser().read_text(encoding="utf-8"))
        return Account.from_key(Account.decrypt(document, secret))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise WalletError(f"{path} is not a key file ({type(err).__name__})") from None
    except Exception as err:  # its text may quote what it was given
        raise WalletError(f"the passphrase does not open {path} ({type(err).__name__})") from None


# ---------------------------------------------------------------- the chain


@dataclass(frozen=True)
class Window:
    """A round on the chain."""

    commit_until: int
    reveal_until: int
    name: str


class Wallet:
    """The owner's account on the contracts behind one RoundCoordinator."""

    def __init__(self, account: Any, rpc_url: str, coordinator: str) -> None:
        from web3 import Web3

        self.account, self._url = account, rpc_url
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", coordinator):
            raise WalletError("--coordinator must be a contract address, 0x and 40 digits")
        self.w3: Any = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 15.0}))
        try:
            self.chain_id = int(self.w3.eth.chain_id)
        except Exception as err:
            raise WalletError(f"the chain does not answer ({type(err).__name__})") from None
        if self.chain_id not in STAKE_CHAINS:
            known = " and ".join(f"{n} ({name})" for n, name in STAKE_CHAINS.items())
            raise WalletError(f"chain {self.chain_id} is refused: only the test chains {known}")
        self.confirmations = CONFIRMATIONS.get(self.chain_id, CONFIRMATIONS_ELSEWHERE)
        checksum = Web3.to_checksum_address
        try:
            self.coordinator = self._at("RoundCoordinator", checksum(coordinator))
            self.vault = self._at(
                "StakingVault", checksum(self.coordinator.functions.vault().call())
            )
            self.engine = self._at(
                "SlashingEngine", checksum(self.coordinator.functions.slashingEngine().call())
            )
            self.token = self._at(
                "DeLoRAToken", checksum(self.vault.functions.stakingToken().call())
            )
            self.minimum = int(self.vault.functions.minimumStake().call())
        except Exception as err:
            raise WalletError(
                f"no RoundCoordinator answers at {coordinator} on chain {self.chain_id}"
                f" ({type(err).__name__})"
            ) from None

    def _at(self, name: str, address: str) -> Any:
        return self.w3.eth.contract(address=address, abi=ABI[name])

    @property
    def address(self) -> str:
        return str(self.account.address)

    # ------------------------------------------------------------- looking
    def _ask(self, question: Callable[[], Any]) -> Any:
        try:
            return question()
        except Exception as err:
            raise WalletError(f"the chain does not answer: {self._why(err)}") from None

    def now(self) -> int:
        """The time the next block would have. A local chain makes no block until something is sent,
        so its last one can be old."""
        latest = int(self._ask(lambda: self.w3.eth.get_block("latest")["timestamp"]))
        try:
            return max(latest, int(self.w3.eth.get_block("pending")["timestamp"]))
        except Exception:  # some providers do not show the next block
            return latest

    def staked(self) -> int:
        return int(self._ask(self.vault.functions.stakedBalances(self.address).call))

    def held(self) -> int:
        return int(self._ask(self.token.functions.balanceOf(self.address).call))

    def slashed(self) -> bool:
        return bool(self._ask(self.vault.functions.isSlashedAndBlacklisted(self.address).call))

    def round(self, number: int) -> Window:
        r = self._ask(self.coordinator.functions.rounds(number).call)
        return Window(int(r[0]), int(r[1]), str(r[4]))

    def status(self, number: int) -> int:
        ask = self.coordinator.functions.getParticipantStatus(number, self.address)
        return int(self._ask(ask.call))

    # ------------------------------------------------------------- signing
    def prove(self, run_id: str, node_id: str) -> str:
        """The signature that ties this wallet to a node (EIP-712)."""
        from eth_account.messages import encode_typed_data

        message = wallet_message(
            self.chain_id, self.coordinator.address, run_id, node_id, self.address
        )
        signed = self.account.sign_message(encode_typed_data(full_message=message))
        return "0x" + bytes(signed.signature).hex()

    def _send(self, call: Any, what: str) -> str:
        """One transaction, simulated first so that a refusal costs nothing."""
        try:
            gas = int(call.estimate_gas({"from": self.address}) * 1.25)
            tip = int(self.w3.eth.max_priority_fee)
            base = int(self.w3.eth.get_block("latest").get("baseFeePerGas") or 0)
            tx = call.build_transaction(
                {
                    "from": self.address,
                    "nonce": self.w3.eth.get_transaction_count(self.address, "pending"),
                    "chainId": self.chain_id,
                    "gas": gas,
                    "maxPriorityFeePerGas": tip,
                    "maxFeePerGas": 2 * base + tip,
                }
            )
            sent = self.w3.eth.send_raw_transaction(
                self.account.sign_transaction(tx).raw_transaction
            )
        except Exception as err:
            kind = NeedsFundsError if "insufficient funds" in str(err).lower() else WalletError
            raise kind(f"{what} was refused: {self._why(err)}") from None
        return self._confirmed(sent, what)

    def _confirmed(self, sent: Any, what: str) -> str:
        """Wait until the chain has kept the transaction; its hash."""
        from web3.exceptions import TransactionNotFound

        name = "0x" + bytes(sent).hex()
        failed = ""
        end = time.monotonic() + WAIT_S
        while time.monotonic() < end:
            try:
                receipt = self.w3.eth.get_transaction_receipt(sent)
                if self.w3.eth.block_number - receipt["blockNumber"] + 1 >= self.confirmations:
                    if receipt["status"] != 1:
                        raise WalletError(f"{what} failed on the chain: {name}")
                    return name
                failed = ""
            except WalletError:
                raise
            except TransactionNotFound:
                failed = ""  # no block has it yet: this is what waiting is for
            except Exception as err:
                failed = f"; the provider's last answer: {self._why(err)}"
            time.sleep(0.2 if self.chain_id == 31337 else 1.0)
        raise WalletError(f"{what} was sent, but is not confirmed yet: {name}{failed}")

    def _why(self, err: Exception) -> str:
        """The error without the provider's address, which may hold a key."""
        text = " ".join(str(err).replace(self._url, "the provider").split())
        if "insufficient funds" in text.lower():
            return "this wallet has no ETH left for fees"
        return re.sub(r"https?://\S+", "the provider", text)[:300] or type(err).__name__

    def stake(self) -> int:
        """Bring the stake up to the minimum. Returns what was deposited."""
        if self.slashed():
            raise WalletError("the stake of this wallet was taken; it cannot take part any more")
        lacks = self.minimum - self.staked()
        if lacks <= 0:
            return 0
        held = self.held()
        if held < lacks:
            raise NeedsFundsError(
                f"{self.address} has {held / DLORA:g} DLORA and needs {lacks / DLORA:g} more in"
                " stake; ask the operator for test tokens"
            )
        vault = self.vault.address
        if int(self._ask(self.token.functions.allowance(self.address, vault).call)) < lacks:
            # exactly the stake, never without a limit
            self._send(self.token.functions.approve(vault, lacks), "the approval")
        self._send(self.vault.functions.depositStake(lacks), "the stake")
        return lacks

    def commit(self, number: int, commitment: bytes) -> str:
        return self._send(
            self.coordinator.functions.submitCommitment(number, commitment), "the commitment"
        )

    def reveal(self, number: int, payload: bytes, salt: bytes) -> str:
        uri = f"sha256:{payload.hex()}"
        return self._send(
            self.coordinator.functions.revealUpdate(number, payload, salt, uri), "the reveal"
        )

    def appeal(self, number: int, reason: str) -> str:
        return self._send(self.engine.functions.appealAnomalyReport(number, reason), "the appeal")

    def withdraw(self) -> int:
        amount = self.staked()
        if amount == 0:
            raise WalletError("there is no stake to withdraw")
        self._send(self.vault.functions.withdrawStake(amount), "the withdrawal")
        return amount


def commitment(number: int, address: str, chain_id: int, payload: bytes, salt: bytes) -> bytes:
    """``RoundCoordinator.computeExpectedCommitment``, computed here: asking the provider would
    show it the salt before the reveal."""
    from eth_abi.abi import encode
    from eth_utils.crypto import keccak

    kinds = ["uint256", "address", "uint256", "bytes32", "bytes32"]
    return bytes(keccak(encode(kinds, [number, address, chain_id, payload, salt])))


# ---------------------------------------------------------------- what a round needs


@dataclass(frozen=True)
class Secret:
    """Hash and salt of a round's update. On disk before the commitment goes out: without the salt
    nobody can reveal, and a restart must not lose it."""

    payload: bytes
    salt: bytes


def secret_file(folder: Path, number: int) -> Path:
    return folder / f"chain-round-{number}.json"


def load_secret(folder: Path, number: int) -> Secret | None:
    path = secret_file(folder, number)
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return Secret(bytes.fromhex(doc["payload"]), bytes.fromhex(doc["salt"]))
    except (OSError, ValueError, KeyError, TypeError):
        raise WalletError(
            f"{path} is damaged; without it round {number} cannot be revealed"
        ) from None


def keep_secret(folder: Path, number: int, payload: bytes) -> Secret:
    """The secret of a round; made once."""
    known = load_secret(folder, number)
    if known is not None and known.payload == payload:
        return known
    made = Secret(payload, secrets.token_bytes(32))
    path = secret_file(folder, number)
    path.unlink(missing_ok=True)  # another file than before, and nothing was committed yet
    _write_new(path, json.dumps({"payload": payload.hex(), "salt": made.salt.hex()}))
    return made


# ---------------------------------------------------------------- the commands


def _connect(args: argparse.Namespace) -> Wallet:
    url = args.rpc or os.environ.get(RPC_ENV, "")
    if not url:
        raise WalletError(f"give the chain's address with --rpc or {RPC_ENV}")
    return Wallet(open_key(args.file, passphrase()), url, args.coordinator)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m delora_client.wallet",
        description="The wallet of a node (test chains only).",
    )
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (
        ("new", "make an encrypted key file"),
        ("show", "address, stake and balance"),
        ("stake", "deposit the minimum stake"),
        ("withdraw", "take the stake back, once no round holds it"),
        ("appeal", "object to a report against this wallet"),
    ):
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("--file", type=Path, required=True, help="the encrypted key file")
        if name != "new":
            p.add_argument("--rpc", help=f"JSON-RPC address of the chain (or {RPC_ENV})")
            p.add_argument("--coordinator", required=True, help="address of the RoundCoordinator")
        if name == "appeal":
            p.add_argument("--round", type=int, required=True, help="the round's number there")
            p.add_argument("--reason", required=True, help="is written to the chain, for everybody")
    args = ap.parse_args(argv)
    try:
        if args.command == "new":
            address = new_key(args.file, passphrase())
            print(f"Wallet {address} in {args.file}")
            print("Keep a copy of the file and of the passphrase. Nobody can make them again.")
            return 0
        w = _connect(args)
        if args.command == "stake":
            print(f"Deposited {w.stake() / DLORA:g} DLORA")
        elif args.command == "withdraw":
            print(f"Withdrew {w.withdraw() / DLORA:g} DLORA")
        elif args.command == "appeal":
            print(f"Appealed in round {args.round}: {w.appeal(args.round, args.reason)}")
        eth = int(w.w3.eth.get_balance(w.address))
        held = w.held()
        print(f"Wallet   {w.address} on {STAKE_CHAINS[w.chain_id]}")
        state = "  (slashed)" if w.slashed() else ""
        print(f"Stake    {w.staked() / DLORA:g} of {w.minimum / DLORA:g} DLORA{state}")
        print(f"Balance  {held / DLORA:g} DLORA, {eth / DLORA:.4g} ETH")
    except WalletError as err:
        print(f"Stopped: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
