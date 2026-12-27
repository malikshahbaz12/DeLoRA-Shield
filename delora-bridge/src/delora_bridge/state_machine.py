"""One round from its verdicts to the end on the chain (plan section 3.3, ADR-020 A).

    enrol -> start_round -> seal -> commit -> reveal -> (mark_unrevealed) -+-> finalize        clean
                                                                           +-> report -> dispute --+-> execute
                                                                                                   +-> cancelled

``settle`` may be called at any moment and any number of times. It asks the chain where the round
stands and does what comes next, until something has to be waited for. So a bridge that was killed
goes on where the chain is, and a second pass over a settled round sends nothing.

Only BLOCK is reported. Quarantine and Reject keep an update out of the model and cost no stake.
``seal`` writes the hash of the verdicts to the chain, for every round (ADR-028).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import partial
from typing import Any, Protocol

from eth_abi.abi import encode
from eth_account.signers.local import LocalAccount
from eth_utils.address import to_checksum_address
from eth_utils.crypto import keccak

from delora_api.db import utcnow
from delora_api.db.models import ChainRound
from delora_bridge import abi
from delora_bridge.chain_client import ChainClient, Deployment
from delora_bridge.keys import Keyring
from delora_bridge.records import Records, StepKey
from delora_bridge.sender import Batch, Sender, Want
from delora_bridge.settings import BridgeSettings
from delora_bridge.store import Library
from delora_bridge.verdicts import ClientFacts, RoundFacts, file_hash, merged_model
from delora_common.logging_utils import get_logger

log = get_logger("bridge.rounds")


class Phase(IntEnum):
    """``RoundCoordinator.RoundPhase``."""

    UNINITIALIZED = 0
    COMMIT = 1
    REVEAL = 2
    VERIFYING = 3
    FINALIZED = 4


class Participant(IntEnum):
    """``RoundCoordinator.ParticipantStatus``."""

    NONE = 0
    COMMITTED = 1
    REVEALED = 2
    EXPIRED_UNREVEALED = 3
    SLASHED = 4


class ReportStatus(IntEnum):
    """``SlashingEngine.ReportStatus``."""

    NONE = 0
    PROPOSED = 1
    APPEALED = 2
    EXECUTED = 3
    CANCELLED = 4


OUTCOME = {
    ReportStatus.EXECUTED: "slashed",
    ReportStatus.CANCELLED: "cancelled",
    ReportStatus.NONE: "clean",
}
#: A client gets gas for this much work, and more of it when it has less than a third left. A
#: round costs a client about 300,000 gas, its enrolment about 200,000.
GAS_BUDGET = 3_000_000
#: One of several nodes behind an address may not show a payment at once: do not pay twice.
PAY_AGAIN_AFTER_S = 60.0


@dataclass(frozen=True)
class Standing:
    """How far ``settle`` came: ``settled``, ``failed`` or ``waiting``."""

    state: str
    #: chain time before which looking again is useless; None: look at the next opportunity
    until: int | None = None
    note: str = ""


WAITING = Standing("waiting")


class _ParkedError(Exception):
    """The round cannot go on without a person."""


class OtherSeedError(RuntimeError):
    """The clients of a run had other wallets before: their stake is there, and an open commitment can
    be revealed by them only."""

    def __init__(self, clients: list[str]) -> None:
        more = f" and {len(clients) - 1} more" if len(clients) > 1 else ""
        super().__init__(
            f"{clients[0]}{more} had another wallet before: this run needs the seed file it began with"
        )


@dataclass(frozen=True)
class _Round:
    number: int
    commit_deadline: int
    reveal_deadline: int
    report_deadline: int
    phase: Phase


@dataclass(frozen=True)
class _Report:
    status: ReportStatus
    dispute_deadline: int
    appeal_deadline: int


def commitment(number: int, address: str, chain_id: int, payload: bytes, salt: bytes) -> bytes:
    """``RoundCoordinator.computeExpectedCommitment``, computed here: asking the node would show
    it the salt before the reveal."""
    packed = encode(
        ["uint256", "address", "uint256", "bytes32", "bytes32"],
        [number, address, chain_id, payload, salt],
    )
    return bytes(keccak(packed))


class HasAddress(Protocol):
    @property
    def address(self) -> str: ...


@dataclass(frozen=True)
class Wallet:
    """A wallet whose key the bridge does not have: it can look at it and report it (ADR-025)."""

    address: str


def addresses(
    records: Records, keys: Keyring, run_id: str, clients: Iterable[str]
) -> Mapping[str, HasAddress]:
    """The wallets of a run, whoever holds the keys. For a run whose nodes hold them these are the
    proven ones, also of nodes that sent nothing."""
    own = records.own_wallets(run_id)
    if own is None:
        return wallets(records, keys, run_id, clients)
    records.add_wallets(run_id, own)
    return {c: Wallet(a) for c, a in own.items()}


def wallets(
    records: Records, keys: Keyring, run_id: str, clients: Iterable[str]
) -> dict[str, LocalAccount]:
    """The clients' wallets, made from the seed. ``OtherSeedError`` when the run began with others."""
    accounts = {c: keys.client(run_id, c) for c in clients}
    others = records.add_wallets(run_id, {c: a.address for c, a in accounts.items()})
    if others:
        raise OtherSeedError(others)
    return accounts


def _held(accounts: Mapping[str, HasAddress]) -> dict[str, LocalAccount]:
    """The wallets with their keys. A round of nodes that sign themselves is opened before it is
    judged; one that was not cannot be settled any more."""
    if any(isinstance(a, Wallet) for a in accounts.values()):
        raise _ParkedError("the round was judged, but it was never opened on this chain")
    return {c: a for c, a in accounts.items() if isinstance(a, LocalAccount)}


class Settler:
    def __init__(
        self,
        client: ChainClient,
        records: Records,
        sender: Sender,
        keys: Keyring,
        settings: BridgeSettings,
        library: Library,
        stop: threading.Event | None = None,
    ) -> None:
        self.client = client
        self.records = records
        self.sender = sender
        self.keys = keys
        self.settings = settings
        self.library = library
        self.stop = stop or threading.Event()

    @property
    def deployment(self) -> Deployment:
        return self.records.deployment

    # ------------------------------------------------------------- the round
    def settle(self, facts: RoundFacts) -> Standing:
        row = self.records.queue(facts)
        if row.status == "settled":
            return Standing("settled")
        if row.status == "failed":
            return Standing("failed", note=row.error or "")
        try:
            standing = self._settle(facts, row)
        except _ParkedError as exc:
            self.records.update_round(row.id, status="failed", error=str(exc))
            log.error(
                "round parked",
                extra={"run_id": facts.run_id, "round": facts.round_id, "error": str(exc)},
            )
            return Standing("failed", note=str(exc))
        return standing

    def _settle(self, facts: RoundFacts, row: ChainRound) -> Standing:
        clients = {c.client_id: c for c in facts.clients if c.takes_part}
        accounts = addresses(self.records, self.keys, facts.run_id, clients)
        number = self._number(row, facts)
        if number is None:
            self._check_size(clients)
            accounts = _held(accounts)
            if not self.enrol(facts.run_id, facts.round_id, accounts):
                return WAITING
            number = self._start(row, facts)
            if number is None:
                return WAITING
        sealed = False
        while not self.stop.is_set():
            chain = self._round(number)
            if chain.phase is Phase.UNINITIALIZED:  # the chain took the opening block back
                self.records.update_round(row.id, status="queued", chain_round_id=None)
                return WAITING
            sealed = sealed or self._seal(row, number)
            if not sealed:
                return WAITING
            if chain.phase is Phase.FINALIZED:
                return self._close(row, number)
            step = self._verifying if chain.phase is Phase.VERIFYING else self._collecting
            standing = step(facts, row, chain, clients, accounts)
            if standing is not None:
                return standing
        return WAITING

    # ------------------------------------------------------------- for ``own_wallets`` (ADR-025)
    def round_on_chain(self, number: int) -> _Round:
        return self._round(number)

    def number_of(self, name: str) -> int | None:
        return self._by_name(name)

    def participant(self, number: int, wallet: HasAddress) -> Participant:
        return self._status(number, wallet)

    def may_take_part(self, wallet: HasAddress) -> bool:
        """It has the stake and was never slashed."""
        staked = int(self.client.call(self.client.vault.stakedBalances(wallet.address)))
        return staked >= self.deployment.minimum_stake and not self._slashed(wallet)

    def finalize_empty(self, row: ChainRound) -> bool:
        """Finish a round that nobody will judge."""
        number = row.chain_round_id
        assert number is not None
        want = Want(
            StepKey(row.run_id, row.round_id, "finalize"),
            self.keys.operator,
            done=lambda: self._round(number).phase is Phase.FINALIZED,
            function=self.client.coordinator.finalizeRound(number, ""),
        )
        batch = self.sender.run([want])
        return batch.settled and not batch.parked

    def close(self, row: ChainRound, number: int) -> Standing:
        return self._close(row, number)

    def _check_size(self, clients: dict[str, ClientFacts]) -> None:
        most = int(self.deployment.parameters["max_participants"])
        if len(clients) > most:
            raise _ParkedError(f"the round has {len(clients)} clients; the contract takes {most}")

    # ------------------------------------------------------------- the round's number
    def _number(self, row: ChainRound, facts: RoundFacts) -> int | None:
        """The chain's number of this round: from the database, else from the transaction that
        started it, else by its name on the chain."""
        if row.chain_round_id is not None:
            return row.chain_round_id
        started = self.records.find_step(StepKey(facts.run_id, facts.round_id, "start_round"))
        number = (self._from_receipt(started.tx_hash) if started else None) or self._by_name(
            facts.model_version
        )
        if number is not None:
            self.records.update_round(row.id, chain_round_id=number, status="open")
            row.chain_round_id = number
        return number

    def _from_receipt(self, tx_hash: str | None) -> int | None:
        receipt = self.client.receipt(tx_hash) if tx_hash else None
        if receipt is None or not receipt.ok:
            return None
        coordinator = self.deployment.contracts["RoundCoordinator"]
        for item in receipt.logs:
            # the only event of startNewRound; the number is its first indexed argument
            if item["address"] == coordinator and len(item["topics"]) > 1:
                return int.from_bytes(bytes(item["topics"][1]), "big")
        return None

    def _by_name(self, model_version: str) -> int | None:
        """The number of the round with this name. Asks only for rounds the database does not
        know, which are none unless it was lost."""
        known = self.records.numbers()
        for number in range(int(self.client.call(self.client.coordinator.currentRoundId())), 0, -1):
            if number in known:
                continue
            if self.client.call(self.client.coordinator.rounds(number))[4] == model_version:
                return number
        return None

    def _start(self, row: ChainRound, facts: RoundFacts) -> int | None:
        batch = self.sender.run(
            [
                Want(
                    StepKey(facts.run_id, facts.round_id, "start_round"),
                    self.keys.operator,
                    done=lambda: self._by_name(facts.model_version) is not None,
                    function=self.client.coordinator.startNewRound(
                        facts.model_version,
                        self.settings.COMMIT_SECONDS,
                        self.settings.REVEAL_SECONDS,
                    ),
                )
            ]
        )
        self._need(batch)
        return self._number(row, facts) if batch.settled else None

    def _seal(self, row: ChainRound, number: int) -> bool:
        """Write down for good what the firewall decided, before anything is done with it. True when
        it is there, or when these contracts are older and have no place for it. What was changed
        after that is not acted on."""
        if abi.SEALS not in self.deployment.contracts:
            return True
        evidence = bytes.fromhex(row.table_hash.removeprefix("0x"))

        def there() -> bytes:
            return bytes(self.client.call(self.client.seals.sealOf(number)))

        want = Want(
            StepKey(row.run_id, row.round_id, "seal"),
            self.keys.operator,
            done=lambda: any(there()),
            function=self.client.seals.seal(number, evidence),
        )
        batch = self.sender.run([want])
        self._need(batch)
        if batch.settled and there() != evidence:
            raise _ParkedError("the verdicts of this round were changed after they were sealed")
        return batch.settled

    # ------------------------------------------------------------- enrolment
    def enrol(self, run_id: str, round_id: str, accounts: dict[str, LocalAccount]) -> bool:
        """Give every client gas, the minimum stake, and have it deposit that. True when all have
        it. A client that was slashed stays out: the vault takes nothing from it any more."""
        client, need = self.client, self.deployment.minimum_stake
        vault = to_checksum_address(self.deployment.contracts["StakingVault"])
        budget = GAS_BUDGET * client.fee().max_wei
        accounts = {c: a for c, a in accounts.items() if not self._slashed(a)}

        def staked(address: str) -> int:
            return int(client.call(client.vault.stakedBalances(address)))

        def has_gas(address: str) -> bool:
            return client.balance(address) >= budget // 3

        def has_tokens(address: str) -> bool:
            held = int(client.call(client.token.balanceOf(address)))
            return held + staked(address) >= need

        def may_take(address: str) -> bool:
            allowed = int(client.call(client.token.allowance(address, vault)))
            return allowed + staked(address) >= need

        def has_stake(address: str) -> bool:
            return staked(address) >= need

        thirsty = {c: a for c, a in accounts.items() if not has_gas(a.address)}
        missing = {c: need - s for c, a in accounts.items() if (s := staked(a.address)) < need}
        self._check_purse(
            budget * len(thirsty),
            sum(m for c, m in missing.items() if not has_tokens(accounts[c].address)),
        )
        for c in thirsty:
            self._pay_again(StepKey(run_id, round_id, "send_gas", c))

        def each(step: str, done: Callable[[str], bool], call: Callable[[str], Any]) -> list[Want]:
            return [
                Want(
                    StepKey(run_id, "", step, c),
                    self.keys.operator if step == "send_stake" else accounts[c],
                    done=partial(done, accounts[c].address),
                    function=call(c),
                )
                for c in missing
            ]

        gas = [
            Want(
                StepKey(run_id, round_id, "send_gas", c),
                self.keys.operator,
                done=partial(has_gas, a.address),
                to=a.address,
                value=budget,
            )
            for c, a in thirsty.items()
        ]
        token = client.token
        stake = each(
            "send_stake", has_tokens, lambda c: token.transfer(accounts[c].address, missing[c])
        )
        approve = each("approve", may_take, lambda c: token.approve(vault, missing[c]))
        deposit = each("deposit", has_stake, lambda c: client.vault.depositStake(missing[c]))
        for wants in (gas + stake, approve, deposit):
            batch = self.sender.run(wants)
            self._need(batch)
            if not batch.settled:
                return False
        return True

    def _check_purse(self, wei: int, tokens: int) -> None:
        """Say plainly that the operator has too little, before anything is sent."""
        operator = self.keys.operator.address
        has = self.client.balance(operator)
        if has < wei:
            raise _ParkedError(
                f"the operator {operator} has {has / 10**18:.4g} ETH; the clients need"
                f" {wei / 10**18:.4g} ETH for gas"
            )
        if (
            tokens
            and (held := int(self.client.call(self.client.token.balanceOf(operator)))) < tokens
        ):
            raise _ParkedError(
                f"the operator {operator} has {held / 10**18:g} DLORA; the clients' stakes need"
                f" {tokens / 10**18:g}"
            )

    def _pay_again(self, key: StepKey) -> None:
        """Gas that was paid a while ago and is used up: fees have risen since."""
        step = self.records.find_step(key)
        if step is None or step.status != "confirmed":
            return
        if (utcnow() - step.updated_utc).total_seconds() > PAY_AGAIN_AFTER_S:
            self.records.update_step(
                step, status="pending", tx_hash=None, nonce=None, earlier_tx=[]
            )

    # ------------------------------------------------------------- commit and reveal
    def _collecting(
        self,
        facts: RoundFacts,
        row: ChainRound,
        chain: _Round,
        clients: dict[str, ClientFacts],
        accounts: Mapping[str, HasAddress],
    ) -> Standing | None:
        now = self.client.now()
        mine = {} if self._nodes_sign(accounts) else _held(accounts)
        if now <= chain.commit_deadline:
            batch = self.sender.run(self._commits(facts, chain, clients, mine))
            return self._pass(chain.commit_deadline) if batch.settled else WAITING
        if now <= chain.reveal_deadline:
            batch = self.sender.run(self._reveals(facts, chain, clients, mine))
            return self._pass(chain.reveal_deadline) if batch.settled else WAITING
        return self._decide(facts, row, chain, clients, accounts, now)

    @staticmethod
    def _nodes_sign(accounts: Mapping[str, HasAddress]) -> bool:
        return any(isinstance(a, Wallet) for a in accounts.values())

    def _commits(
        self,
        facts: RoundFacts,
        chain: _Round,
        clients: dict[str, ClientFacts],
        accounts: dict[str, LocalAccount],
    ) -> list[Want]:
        wants = []
        for c, a in accounts.items():
            declared = clients[c].declared_sha256
            if declared is None or self._slashed(a):
                continue
            wants.append(
                Want(
                    StepKey(facts.run_id, facts.round_id, "commit", c),
                    a,
                    done=self._is_past(chain.number, a, Participant.NONE),
                    function=self.client.coordinator.submitCommitment(
                        chain.number,
                        commitment(
                            chain.number,
                            a.address,
                            self.deployment.chain_id,
                            bytes.fromhex(declared),
                            self._salt(facts, c),
                        ),
                    ),
                )
            )
        return wants

    def _reveals(
        self,
        facts: RoundFacts,
        chain: _Round,
        clients: dict[str, ClientFacts],
        accounts: dict[str, LocalAccount],
    ) -> list[Want]:
        """Only a file that is the one it was declared to be is revealed. A client that sent
        another one is marked as unrevealed later: that is what the contract can tell from outside."""
        wants = []
        for c, a in accounts.items():
            declared = clients[c].declared_sha256
            if declared is None or not clients[c].revealable:
                continue
            if self._status(chain.number, a) is Participant.NONE:
                continue
            wants.append(
                Want(
                    StepKey(facts.run_id, facts.round_id, "reveal", c),
                    a,
                    done=self._is_past(chain.number, a, Participant.COMMITTED),
                    function=self.client.coordinator.revealUpdate(
                        chain.number,
                        bytes.fromhex(declared),
                        self._salt(facts, c),
                        self.library.address(clients[c].file, declared),
                    ),
                )
            )
        return wants

    def _salt(self, facts: RoundFacts, client_id: str) -> bytes:
        return self.keys.salt(self.records.id, facts.run_id, facts.round_id, client_id)

    # ------------------------------------------------------------- report, or finish without one
    def _decide(
        self,
        facts: RoundFacts,
        row: ChainRound,
        chain: _Round,
        clients: dict[str, ClientFacts],
        accounts: Mapping[str, HasAddress],
        now: int,
    ) -> Standing | None:
        status = {c: self._status(chain.number, a) for c, a in accounts.items()}
        missing = [c for c, s in status.items() if s is Participant.COMMITTED]
        if missing:
            batch = self.sender.run(
                [
                    Want(
                        StepKey(facts.run_id, facts.round_id, "mark_unrevealed", c),
                        self.keys.operator,
                        done=self._is_past(chain.number, accounts[c], Participant.COMMITTED),
                        function=self.client.coordinator.markUnrevealedTimeout(
                            chain.number, accounts[c].address
                        ),
                    )
                    for c in missing
                ]
            )
            if not batch.settled:
                return WAITING
        known, merged = merged_model(facts.folder)
        if not known:
            return Standing("waiting", note="the run is still merging the updates")
        uri = self.library.address(merged, file_hash(merged)) if merged else ""
        guilty = [
            c
            for c in facts.blocked
            if status.get(c) is Participant.REVEALED and not self._slashed(accounts[c])
        ]
        if guilty and now <= chain.report_deadline:
            nodes: list[str] = [accounts[c].address for c in guilty]
            council = self.deployment.council
            signatures: list[bytes] = []
            if council is not None:
                signed, refused = self.records.ask_validators(row, council, nodes, uri)
                if len(council.members) - refused < council.needed:
                    log.error(
                        "the validators refused the report",
                        extra={"run_id": facts.run_id, "round": facts.round_id, "no": refused},
                    )
                    self.records.update_round(row.id, outcome="refused")
                    batch = self.sender.run([self._finalize(facts, chain, uri)])
                    self._need(batch)
                    return None if batch.settled else WAITING
                if len(signed) < council.needed:
                    note = f"{len(signed)} of {council.needed} validators have signed"
                    return Standing("waiting", note=note)
                # the contract wants them in the order of the addresses
                first = sorted(signed, key=lambda a: int(a, 16))[: council.needed]
                signatures = [bytes.fromhex(signed[a].removeprefix("0x")) for a in first]
            batch = self.sender.run([self._report(row, chain, nodes, uri, signatures)])
        else:
            if guilty:
                log.error(
                    "too late to report",
                    extra={"run_id": facts.run_id, "round": facts.round_id, "clients": guilty},
                )
                self.records.update_round(row.id, outcome="expired")
            batch = self.sender.run([self._finalize(facts, chain, uri)])
        self._need(batch)
        return None if batch.settled else WAITING

    def _report(
        self, row: ChainRound, chain: _Round, nodes: list[str], uri: str, signatures: list[bytes]
    ) -> Want:
        """The table in the database is the evidence, also after an update of the firewall."""
        evidence = bytes.fromhex(row.table_hash.removeprefix("0x"))
        report = (chain.number, evidence, nodes, uri)
        return Want(
            StepKey(row.run_id, row.round_id, "report"),
            self.keys.reporter,
            done=lambda: self._report_of(chain.number).status is not ReportStatus.NONE,
            function=(
                self.client.council.propose(*report, signatures)
                if self.deployment.council is not None
                else self.client.engine.proposeAnomalyReport(*report)
            ),
        )

    def _finalize(self, facts: RoundFacts, chain: _Round, uri: str) -> Want:
        return Want(
            StepKey(facts.run_id, facts.round_id, "finalize"),
            self.keys.operator,
            done=lambda: self._round(chain.number).phase is Phase.FINALIZED,
            function=self.client.coordinator.finalizeRound(chain.number, uri),
        )

    # ------------------------------------------------------------- dispute and slash
    def _verifying(
        self,
        facts: RoundFacts,
        row: ChainRound,
        chain: _Round,
        clients: dict[str, ClientFacts],
        accounts: Mapping[str, HasAddress],
    ) -> Standing | None:
        report = self._report_of(chain.number)
        now = self.client.now()
        if report.status is ReportStatus.APPEALED:
            if now <= report.appeal_deadline:
                return Standing("waiting", note="an appeal waits for the arbiter")
            step, function = "cancel_appeal", self.client.engine.cancelUnresolvedAppeal
        else:
            if now <= report.dispute_deadline:
                if self.settings.FAST_FORWARD and (left := self._hold_left(facts)) > 0:
                    return Standing("waiting", note=f"open for an appeal, {left:.0f} s")
                return self._pass(report.dispute_deadline)
            step, function = "execute", self.client.engine.finalizeAndExecuteSlash
        batch = self.sender.run(
            [
                Want(
                    StepKey(facts.run_id, facts.round_id, step),
                    self.keys.operator,
                    done=lambda: self._round(chain.number).phase is Phase.FINALIZED,
                    function=function(chain.number),
                )
            ]
        )
        self._need(batch)
        return None if batch.settled else WAITING

    def _hold_left(self, facts: RoundFacts) -> float:
        """Real seconds that a report still stays open although the clock could be moved."""
        reported = self.records.find_step(StepKey(facts.run_id, facts.round_id, "report"))
        if reported is None or reported.sent_utc is None:
            return 0.0
        gone = (utcnow() - reported.sent_utc).total_seconds()
        return self.settings.FAST_FORWARD_HOLD_S - gone

    def _close(self, row: ChainRound, number: int) -> Standing:
        fresh = self.records.round(row.run_id, row.round_id)
        kept = ("expired", "refused")
        outcome = fresh.outcome if fresh is not None and fresh.outcome in kept else None
        self.records.close_case(row.id)
        outcome = outcome or OUTCOME.get(self._report_of(number).status, "clean")
        self.records.update_round(
            row.id, status="settled", outcome=outcome, settled_utc=utcnow(), error=None
        )
        log.info(
            "round settled",
            extra={"run_id": row.run_id, "round": row.round_id, "number": number, "end": outcome},
        )
        return Standing("settled", note=outcome)

    # ------------------------------------------------------------- waiting
    def _pass(self, deadline: int) -> Standing | None:
        """Get past a deadline: move a local chain's clock, or come back when it is over."""
        if self.settings.FAST_FORWARD:
            self.client.move_clock(deadline + 1)
            return None
        return Standing("waiting", until=deadline + 1)

    def _need(self, batch: Batch) -> None:
        """These steps must work, or the round stops here."""
        if batch.parked:
            key, error = next(iter(batch.parked.items()))
            more = f" (and {len(batch.parked) - 1} more)" if len(batch.parked) > 1 else ""
            who = f" of {key.client_id}" if key.client_id else ""
            raise _ParkedError(f"{key.step}{who}: {error}{more}")

    # ------------------------------------------------------------- what the chain says
    def _round(self, number: int) -> _Round:
        r: Any = self.client.call(self.client.coordinator.rounds(number))
        return _Round(number, int(r[0]), int(r[1]), int(r[2]), Phase(r[3]))

    def _report_of(self, number: int) -> _Report:
        r: Any = self.client.call(self.client.engine.getReport(number))
        return _Report(ReportStatus(r[2]), int(r[3]), int(r[4]))

    def _status(self, number: int, account: HasAddress) -> Participant:
        ask = self.client.coordinator.getParticipantStatus(number, account.address)
        return Participant(self.client.call(ask))

    def _is_past(self, number: int, account: HasAddress, status: Participant) -> Callable[[], bool]:
        return lambda: self._status(number, account) > status

    def _slashed(self, account: HasAddress) -> bool:
        return bool(self.client.call(self.client.vault.isSlashedAndBlacklisted(account.address)))
