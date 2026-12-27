"""The commands of ``delora-bridge`` (docs/ops/BRIDGE_RUNBOOK.md).

``run`` is the bridge itself; the others look, prepare or repair. Deciding an appeal is a command
of its own with a key of its own, and never a page or a web address. No command takes a key or a
passphrase as an argument, because other users of a computer can read those.
"""

from __future__ import annotations

import argparse
import getpass
import json
import signal
import socket
import sys
import time
from pathlib import Path
from types import FrameType
from typing import Any, TypeVar

from pydantic import ValidationError
from pydantic_settings import BaseSettings
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from delora_api.db import Database, migrate
from delora_api.db.coltypes import iso
from delora_api.db.models import ChainBridge, ChainDeployment, ChainStep
from delora_api.settings import Settings
from delora_bridge import abi
from delora_bridge import keys as keyfiles
from delora_bridge.bridge import (
    STALE_S,
    Bridge,
    LostSlotError,
    alive,
    check_roles,
    database_ready,
    running_bridge,
    signer_of,
)
from delora_bridge.chain_client import (
    ChainClient,
    ChainDownError,
    ChainReplacedError,
    Deployment,
    NodeError,
    RefusedError,
)
from delora_bridge.keys import Keyring, arbiter_key, service_keys
from delora_bridge.records import Records
from delora_bridge.sender import Sender
from delora_bridge.settings import BridgeSettings, ConfigError, read_secret
from delora_bridge.state_machine import (
    GAS_BUDGET,
    OtherSeedError,
    Participant,
    Phase,
    ReportStatus,
    Settler,
    addresses,
    wallets,
)
from delora_bridge.store import Library, make_store
from delora_bridge.verdicts import NotReadableError, RoundFacts, Rounds, table_hash

S = TypeVar("S", bound=BaseSettings)
#: How long a command waits for its transaction: a block of a public chain takes a moment.
WAIT_S = 180.0
PROBLEMS = (ChainDownError, ChainReplacedError, NodeError, NotReadableError, OtherSeedError)


class CommandError(RuntimeError):
    """A command that cannot do what was asked; the message says why."""


def say(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def load(kind: type[S]) -> S:
    """Settings from the environment. An error names the setting, never the value it had."""
    try:
        return kind()
    except ValidationError as exc:
        prefix = kind.model_config.get("env_prefix", "")
        lines = [
            "".join(f"{prefix}{p}: " for p in e["loc"]) + e["msg"].removeprefix("Value error, ")
            for e in exc.errors(include_input=False, include_url=False, include_context=False)
        ]
        raise ConfigError("; ".join(lines)) from None


class Desk:
    """What most commands need: settings, database, chain and keys, each made when it is asked."""

    def __init__(self) -> None:
        self.settings = load(BridgeSettings)
        self.api = load(Settings)
        self.db = Database(self.api.DATABASE_URL)
        self.rounds = Rounds(self.api)
        self.client = ChainClient(self.settings)
        self._keys: Keyring | None = None
        self._deployment: Deployment | None = None

    @property
    def keys(self) -> Keyring:
        if self._keys is None:
            self._keys = service_keys(self.settings)
        return self._keys

    @property
    def deployment(self) -> Deployment:
        if self._deployment is None:
            self._deployment = self.client.connect()
        return self._deployment

    def records(self) -> Records:
        database_ready(self.api, self.db)
        records = Records(self.db, self.deployment)
        records.seen()
        return records

    def settler(self, records: Records) -> Settler:
        check_roles(self.deployment, self.keys)
        sender = Sender(self.client, records, self.settings)
        library = Library(self.db, make_store(self.settings))
        return Settler(self.client, records, sender, self.keys, self.settings, library)

    def need_run(self, run_id: str) -> None:
        if not self.rounds.exists(run_id):
            raise CommandError(f"there is no run {run_id} in {self.api.RUNS_DIR}")

    def send(self, account: Any, function: Any) -> str:
        """Send one call and wait for it. For commands that no step of the bridge covers."""
        self.client.simulate(function, account.address)
        return self._out(account, function=function)

    def pay(self, account: Any, to: str, value: int) -> str:
        return self._out(account, to=to, value=value)

    def _out(self, account: Any, **what: Any) -> str:
        nonce = self.client.next_nonce(account.address)
        signed = self.client.sign(account, nonce, self.client.fee(), **what)
        self.client.broadcast(signed)
        deadline = time.monotonic() + WAIT_S
        while time.monotonic() < deadline:
            receipt = self.client.receipt(signed.tx_hash)
            if receipt is not None:
                if not receipt.ok:
                    raise CommandError(
                        f"{signed.tx_hash} was refused: {self.client.why(signed.tx_hash)}"
                    )
                return signed.tx_hash
            time.sleep(0.2)
        raise CommandError(f"{signed.tx_hash} was sent, but it is in no block yet")


# ---------------------------------------------------------------- run, check


def cmd_run(_args: argparse.Namespace) -> int:
    bridge = Bridge(load(BridgeSettings), load(Settings))

    def stop(_sig: int, _frame: FrameType | None) -> None:
        bridge.request_stop()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        bridge.run()
    except LostSlotError as exc:
        sys.stderr.write(f"delora-bridge: {exc}\n")
        return 3
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    """For the container's health: is the bridge of this computer alive?"""
    with Database(load(Settings).DATABASE_URL).session() as s:
        row = s.scalars(
            select(ChainBridge).where(
                ChainBridge.hostname == socket.gethostname(), ChainBridge.slot.is_not(None)
            )
        ).first()
    # The process that asks is another one, so only the heartbeat counts here.
    return 0 if row is not None and alive(row) else 1


# ---------------------------------------------------------------- looking


def _status(desk: Desk) -> dict[str, Any]:
    if not migrate.is_current(desk.db.url):  # looking must not change a database
        raise CommandError(
            "the database's tables are not up to date: start the API or the bridge once, or run"
            " `python -m delora_api db upgrade`"
        )
    with desk.db.session() as s:
        bridge = s.scalars(
            select(ChainBridge).order_by(ChainBridge.heartbeat_utc.desc()).limit(1)
        ).first()
        deployment = s.scalars(
            select(ChainDeployment).order_by(ChainDeployment.last_seen_utc.desc()).limit(1)
        ).first()
    out: dict[str, Any] = {
        "bridge": None
        if bridge is None
        else {
            "running": alive(bridge),
            "state": bridge.state if alive(bridge) else "stopped",
            "message": bridge.message,
            "host": bridge.hostname,
            "pid": bridge.pid,
            "heartbeat_utc": iso(bridge.heartbeat_utc),
            "block": bridge.block_number,
            "settings": bridge.settings,
        },
        "deployment": None,
        "runs": [],
        "open_steps": [],
    }
    if deployment is None:
        return out
    out["deployment"] = {
        "id": deployment.id,
        "chain_id": deployment.chain_id,
        "contracts": deployment.contracts,
        "roles": deployment.roles,
        "indexed_block": deployment.indexed_block,
    }
    known = Records(
        desk.db,
        Deployment(
            deployment.chain_id,
            deployment.genesis_hash,
            deployment.contracts,
            deployment.roles,
            deployment.parameters,
            deployment.first_block,
        ),
    )
    for a in known.attachments():
        rounds = known.rounds(a.run_id)
        out["runs"].append(
            {
                "run_id": a.run_id,
                "attached_by": a.source,
                "problem": a.problem,
                "rounds": [
                    {
                        "round_id": r.round_id,
                        "number": r.chain_round_id,
                        "status": r.status,
                        "phase": r.phase,
                        "outcome": r.outcome,
                        "error": r.error,
                    }
                    for r in rounds
                ],
            }
        )
    for step in known.open_steps():
        out["open_steps"].append(
            {
                "id": step.id,
                "run_id": step.run_id,
                "round_id": step.round_id or None,
                "step": step.step,
                "client_id": step.client_id or None,
                "status": step.status,
                "attempts": step.attempts,
                "tx": step.tx_hash,
                "error": step.error,
            }
        )
    return out


def cmd_status(args: argparse.Namespace) -> int:
    desk = Desk()
    found = _status(desk)
    if args.json:
        say(json.dumps(found, indent=1))
        return 0
    b = found["bridge"]
    if b is None:
        say("No bridge has run on this database yet. Start one with: delora-bridge run")
    elif b["running"]:
        say(f"Bridge     {b['state']} on {b['host']} (process {b['pid']}), block {b['block']}")
        if b["message"]:
            say(f"           {b['message']}")
    else:
        say(f"Bridge     stopped (last heartbeat {b['heartbeat_utc']} on {b['host']})")
    d = found["deployment"]
    if d is None:
        say("Contracts  none seen yet")
        return 0
    say(f"Contracts  chain {d['chain_id']}, events read up to block {d['indexed_block']}")
    for name, address in d["contracts"].items():
        say(f"           {name:<18} {address}")
    if not found["runs"]:
        say("Runs       none attached. Attach one with: delora-bridge attach --run RUN")
    for run in found["runs"]:
        say(f"Run        {run['run_id']} (attached: {run['attached_by']})")
        if run["problem"]:
            say(f"           {run['problem']}")
        for r in run["rounds"]:
            number = f"#{r['number']}" if r["number"] is not None else "-"
            end = r["outcome"] or r["phase"] or ""
            say(f"           {r['round_id']}  {number:<6} {r['status']:<8} {end}")
            if r["error"]:
                say(f"             {r['error']}")
    for s in found["open_steps"]:
        who = " ".join(p for p in (s["run_id"], s["round_id"], s["client_id"]) if p)
        say(f"Step {s['id']:<5} {s['status']:<8} {s['step']} {who} (attempts: {s['attempts']})")
        for line in (s["error"], s["tx"]):
            if line:
                say(f"             {line}")
    if any(s["status"] == "failed" for s in found["open_steps"]):
        say("Parked steps start again with: delora-bridge retry --run RUN")
    return 0


def _facts(desk: Desk, run_id: str, round_id: str | None) -> list[RoundFacts]:
    desk.need_run(run_id)
    finished = desk.rounds.finished(run_id)
    if round_id is not None:
        if round_id not in finished:
            raise CommandError(f"{run_id} has no finished round {round_id}")
        finished = [round_id]
    if not finished:
        raise CommandError(f"{run_id} has no finished round yet")
    return [desk.rounds.facts(run_id, r) for r in finished]


def cmd_dry_run(args: argparse.Namespace) -> int:
    """What the bridge would do with a run, without sending anything."""
    desk = Desk()
    rounds = _facts(desk, args.run, args.round)
    client, need = desk.client, desk.deployment.minimum_stake
    accounts = {
        c.client_id: desk.keys.client(args.run, c.client_id)
        for facts in rounds
        for c in facts.clients
        if c.takes_part
    }
    out: set[str] = set()
    poor = []
    for name, account in accounts.items():
        if client.call(client.vault.isSlashedAndBlacklisted(account.address)):
            out.add(name)
        elif int(client.call(client.vault.stakedBalances(account.address))) < need:
            poor.append(name)
    say(f"{args.run} on chain {desk.deployment.chain_id}: nothing is sent.")
    say(f"{len(accounts)} clients; {len(poor)} still have to deposit {need / 10**18:g} DLORA each.")
    if out:
        say(f"Slashed before, so they stay out: {', '.join(sorted(out))}")
    for facts in rounds:
        say(f"\n{facts.round_id}  policy {facts.policy_hash[:12]}  evidence {facts.table_hash}")
        for c in facts.clients:
            if not c.takes_part:
                what = "stays out: no hash is known for its update"
            elif c.client_id in out:
                what = "stays out: slashed"
            else:
                what = "commit, " + ("reveal" if c.revealable else "no reveal (another file)")
                if c.verdict == "BLOCK":
                    what += ", reported" if c.revealable else ", not reported (not revealed)"
                    out.add(c.client_id) if c.revealable else None
            address = accounts[c.client_id].address if c.client_id in accounts else "-"
            say(f"  {c.client_id:<16} {c.verdict:<11} {address:<42}  {what}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    """Build a round's evidence again from its files and compare it with what was recorded."""
    desk = Desk()
    records = desk.records()
    row = records.round(args.run, args.round)
    if row is None:
        raise CommandError(f"{args.run} {args.round} was not settled on these contracts")
    version = json.loads(row.verdict_table)["firewall_version"]
    facts = desk.rounds.facts(args.run, args.round, version)
    checks = [
        (
            "the table built from the audit log is the recorded one",
            facts.table == row.verdict_table,
        ),
        (
            "the recorded table has the recorded hash",
            table_hash(row.verdict_table) == row.table_hash,
        ),
    ]
    number = row.chain_round_id
    client = desk.client
    if number is not None:
        taking_part = [c.client_id for c in facts.clients if c.takes_part]
        accounts = addresses(records, desk.keys, args.run, taking_part)
        chain: Any = client.call(client.coordinator.rounds(number))
        checks.append(("the round on the chain has this name", chain[4] == facts.model_version))
        if abi.SEALS in desk.deployment.contracts:
            seal = "0x" + bytes(client.call(client.seals.sealOf(number))).hex()
            checks.append(("the sealed hash is the table's", seal == row.table_hash))
        report: Any = client.call(client.engine.getReport(number))
        if ReportStatus(report[2]) is not ReportStatus.NONE:
            on_chain = "0x" + bytes(report[0]).hex()
            checks.append(("the reported hash is the table's", on_chain == row.table_hash))
            blocked = {accounts[c].address for c in facts.blocked if c in accounts}
            checks.append(("only Blocked clients were reported", set(report[5]) <= blocked))
        for c in facts.clients:
            if c.client_id not in accounts:
                continue
            address = accounts[c.client_id].address
            status = client.call(client.coordinator.getParticipantStatus(number, address))
            if Participant(status) in (Participant.REVEALED, Participant.SLASHED):
                sub: Any = client.call(client.coordinator.submissions(number, address))
                revealed = bytes(sub[1]).hex()
                checks.append(
                    (f"{c.client_id} revealed the judged file", revealed == c.read_sha256)
                )
        if Phase(chain[3]) is not Phase.FINALIZED:
            say("The round is not finished on the chain yet.")
    for text, ok in checks:
        say(f"{'ok    ' if ok else 'FAILED'}  {text}")
    say(f"\n{'All' if all(ok for _, ok in checks) else 'Not all'} {len(checks)} checks passed.")
    return 0 if all(ok for _, ok in checks) else 1


# ---------------------------------------------------------------- runs


def cmd_attach(args: argparse.Namespace) -> int:
    desk = Desk()
    desk.need_run(args.run)
    new = desk.records().attach(args.run, "cli", args.from_round)
    say(f"{args.run} is attached." if new else f"{args.run} was attached already.")
    if running_bridge(desk.db) is None:
        say("No bridge is running. Start one with: delora-bridge run")
    return 0


def cmd_detach(args: argparse.Namespace) -> int:
    done = Desk().records().detach(args.run)
    say(f"{args.run} is no longer settled." if done else f"{args.run} was not attached.")
    return 0 if done else 1


def cmd_enrol(args: argparse.Namespace) -> int:
    """Deposit the clients' stake before the first round is settled."""
    desk = Desk()
    desk.need_run(args.run)
    if (other := running_bridge(desk.db)) is not None:
        raise CommandError(
            f"a bridge is running (process {other.pid} on {other.hostname}) and enrols the clients"
            " itself; two programs with the same keys would disturb each other"
        )
    records = desk.records()
    settler = desk.settler(records)
    accounts = wallets(records, desk.keys, args.run, desk.rounds.clients(args.run))
    deadline = time.monotonic() + WAIT_S
    while not settler.enrol(args.run, "", accounts):
        if time.monotonic() > deadline:
            raise CommandError("the stake is not there yet; look at `delora-bridge status`")
        time.sleep(1.0)
    client = desk.client
    for name, account in accounts.items():
        staked = int(client.call(client.vault.stakedBalances(account.address)))
        say(f"{name:<16} {account.address}  {staked / 10**18:g} DLORA staked")
    return 0


def cmd_fund(args: argparse.Namespace) -> int:
    """Give the nodes of a run test ETH and the test token. Their owners deposit it themselves."""
    desk = Desk()
    records = desk.records()
    own = records.own_wallets(args.run)
    if own is None:
        raise CommandError(f"{args.run} is no live run whose nodes hold their own wallets")
    if not own:
        raise CommandError("no node of this run has proven a wallet yet")
    if (other := running_bridge(desk.db)) is not None and not args.beside_bridge:
        raise CommandError(
            f"a bridge is running (process {other.pid} on {other.hostname}) and pays with the same"
            " key. Stop it first, or say --beside-bridge while no round is being settled"
        )
    check_roles(desk.deployment, desk.keys)
    client, operator = desk.client, desk.keys.operator
    need, budget = desk.deployment.minimum_stake, GAS_BUDGET * client.fee().max_wei
    for name, address in sorted(own.items()):
        if client.call(client.vault.isSlashedAndBlacklisted(address)):
            say(f"{name:<16} {address}  slashed: gets nothing")
            continue
        staked = int(client.call(client.vault.stakedBalances(address)))
        lacks = need - staked - int(client.call(client.token.balanceOf(address)))
        if lacks > 0:
            desk.send(operator, client.token.transfer(address, lacks))
        gas = budget - client.balance(address)
        if gas > 0:
            desk.pay(operator, address, gas)
        say(
            f"{name:<16} {address}  sent {max(lacks, 0) / 10**18:g} DLORA"
            f" and {max(gas, 0) / 10**18:.4g} ETH"
        )
    return 0


def cmd_rehearse(args: argparse.Namespace) -> int:
    """Make a generated run with attackers that get Blocked, and attach it."""
    from delora_bridge import rehearsal
    from delora_common.policy import load_policy

    desk = Desk()
    if not 4 <= args.attackers < args.clients:
        raise CommandError("a ring needs 4 attackers or more, and fewer than there are clients")
    try:
        policy = load_policy(args.policy)
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{args.policy} is not a policy ({type(exc).__name__})") from None
    records = None if args.no_attach else desk.records()  # first: is there a chain at all?
    run_id = rehearsal.make_run(
        desk.api.runs_root(),
        policy,
        rounds=args.rounds,
        clients=args.clients,
        attackers=args.attackers,
        seed=args.seed,
    )
    say(f"{run_id}: {args.rounds} rounds of generated updates, judged by the firewall.")
    if records is not None:
        records.attach(run_id, "cli")
        say("It is attached. Follow it on the page Chain and ledger, or with: delora-bridge status")
    return 0


# ---------------------------------------------------------------- appeals


def cmd_appeal(args: argparse.Namespace) -> int:
    """A client objects to the report against it. In the lab its wallet is held here."""
    desk = Desk()
    records = desk.records()
    row = records.round_by_number(args.round)
    if row is None:
        raise CommandError(f"round {args.round} is not one of this database")
    if args.client not in desk.rounds.clients(row.run_id):
        raise CommandError(f"{row.run_id} has no client {args.client}")
    account = wallets(records, desk.keys, row.run_id, [args.client])[args.client]
    tx = desk.send(account, desk.client.engine.appealAnomalyReport(args.round, args.reason))
    say(f"{args.client} appealed in round {args.round} ({row.run_id} {row.round_id}): {tx}")
    say("The arbiter decides with: delora-bridge resolve-appeal --round N --uphold | --reject")
    return 0


def cmd_resolve_appeal(args: argparse.Namespace) -> int:
    """The arbiter's decision. Needs the chain and the arbiter's key, not the database."""
    settings = load(BridgeSettings)
    desk = Desk()
    account = arbiter_key(settings)
    if desk.deployment.roles["arbiter"] != account.address:
        raise ConfigError(
            f"the contracts' arbiter is {desk.deployment.roles['arbiter']}, but the key belongs to"
            f" {account.address}"
        )
    tx = desk.send(account, desk.client.engine.resolveAppeal(args.round, args.uphold))
    if args.uphold:
        say(f"The appeal is upheld: round {args.round} ends without a slash. {tx}")
    else:
        say(f"The appeal is rejected: the slash of round {args.round} goes on. {tx}")
    return 0


# ---------------------------------------------------------------- repairing


def cmd_retry(args: argparse.Namespace) -> int:
    records = Desk().records()
    if args.run not in {a.run_id for a in records.attachments()}:
        raise CommandError(f"{args.run} is not attached, so the bridge does nothing with it")
    n = records.retry(args.run, args.round)
    say(f"{n} parked steps and rounds start again." if n else "Nothing was parked.")
    return 0


def cmd_replace(args: argparse.Namespace) -> int:
    """Send a waiting transaction again with a higher fee, or put an empty one in its place."""
    desk = Desk()
    records = desk.records()
    with desk.db.session() as s:
        step = s.get(ChainStep, args.step)
    if step is None or step.deployment_id != records.id:
        raise CommandError(f"there is no step {args.step} (`delora-bridge status` lists them)")
    if step.status != "sent" or step.tx_hash is None:
        raise CommandError(f"step {args.step} is {step.status}; only a sent one can be replaced")
    account = signer_of(step, desk.keys)
    if account is None:
        raise CommandError(f"the key that signed step {args.step} is not one of the bridge's")
    sender = Sender(desk.client, records, desk.settings)
    if args.cancel:
        say(f"Cancelled with {sender.cancel(step, account)}. The step is parked.")
    else:
        say(f"Sent again with a higher fee: {sender.replace(step, account)}")
    return 0


# ---------------------------------------------------------------- keys


def _passphrase(value: Any, file: Path | None, name: str) -> str:
    if value is not None or file is not None or not sys.stdin.isatty():
        return read_secret(value, file, name)
    first = getpass.getpass("New passphrase (12 characters or more): ")
    if getpass.getpass("Again: ") != first:
        raise ConfigError("the two passphrases differ; nothing was written")
    return first


def cmd_keys(args: argparse.Namespace) -> int:
    """Make the key files. Prints addresses only."""
    s = load(BridgeSettings)
    names = [args.only] if args.only else ["operator", "reporter", "seed"]
    if args.only == "arbiter":
        secret = _passphrase(s.ARBITER_PASSPHRASE, s.ARBITER_PASSPHRASE_FILE, "ARBITER_PASSPHRASE")
    else:
        secret = _passphrase(s.PASSPHRASE, s.PASSPHRASE_FILE, "PASSPHRASE")
    for name in names:
        path, address = keyfiles.create(args.folder, name, secret)
        shown = "the clients' wallets are derived from it" if name == "seed" else address
        say(f"DELORA_BRIDGE_{name.upper()}_KEYSTORE={path}   # {shown}")
    say("Keep a copy of these files and of the passphrase. Nobody can make them again.")
    return 0


# ---------------------------------------------------------------- the parser


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="delora-bridge",
        description="Settles the firewall's verdicts on the chain: commitments, reveals, reports"
        " and slashes. Settings come from the environment (DELORA_BRIDGE_…).",
    )
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name: str, function: Any, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(function=function)
        return p

    def run_and_round(p: argparse.ArgumentParser, *, round_needed: bool) -> None:
        p.add_argument("--run", required=True, help="the run's id, as in the console")
        p.add_argument("--round", required=round_needed, help="a round of it: round-002")

    add("run", cmd_run, "settle the finished rounds of the attached runs until stopped")
    add("check", cmd_check, f"exit 0 when a bridge here had a heartbeat within {STALE_S:.0f} s")
    p = add("status", cmd_status, "what the bridge does, and what is stuck")
    p.add_argument("--json", action="store_true", help="for other programs")
    p = add("attach", cmd_attach, "settle the finished rounds of a run, now and later")
    p.add_argument("--run", required=True, help="the run's id, as in the console")
    p.add_argument("--from-round", help="leave out the rounds before this one")
    p = add("detach", cmd_detach, "stop settling a run; what is on the chain stays there")
    p.add_argument("--run", required=True)
    p = add("enrol", cmd_enrol, "deposit the stake of a run's clients before its first round")
    p.add_argument("--run", required=True)
    p = add("fund", cmd_fund, "send test ETH and test tokens to nodes with their own wallets")
    p.add_argument("--run", required=True, help="live--…, as in the console")
    p.add_argument("--beside-bridge", action="store_true", help="although a bridge is running")
    p = add("dry-run", cmd_dry_run, "show what would be sent for a run; sends nothing")
    run_and_round(p, round_needed=False)
    p = add("verify", cmd_verify, "build a round's evidence again and compare it with the chain")
    run_and_round(p, round_needed=True)
    p = add("retry", cmd_retry, "let the parked steps of a run start again")
    run_and_round(p, round_needed=False)
    p = add("replace", cmd_replace, "raise the fee of a waiting transaction, or cancel it")
    p.add_argument("--step", type=int, required=True, help="its number in `status`")
    p.add_argument("--cancel", action="store_true", help="put an empty transaction in its place")
    p = add("appeal", cmd_appeal, "a reported client objects to the report")
    p.add_argument("--round", type=int, required=True, help="the round's number on the chain")
    p.add_argument("--client", required=True)
    p.add_argument("--reason", required=True, help="is written to the chain, for everybody")
    p = add("resolve-appeal", cmd_resolve_appeal, "decide an appeal (the arbiter's key)")
    p.add_argument("--round", type=int, required=True, help="the round's number on the chain")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--uphold", action="store_true", help="the client is right: no slash")
    how.add_argument("--reject", action="store_true", help="the report stands: the slash goes on")
    p = add("keys", cmd_keys, "make encrypted key files for a public chain")
    p.add_argument("--folder", type=Path, required=True, help="outside the repository")
    p.add_argument(
        "--only",
        choices=sorted(keyfiles.KEYSTORE_FILES),
        help="one file instead of the bridge's three; the arbiter's is always made like this",
    )
    p = add("rehearse", cmd_rehearse, "make a generated run with Blocked attackers and settle it")
    p.add_argument("--rounds", type=int, default=3, choices=range(1, 11), metavar="1-10")
    p.add_argument("--clients", type=int, default=10, choices=range(5, 21), metavar="5-20")
    p.add_argument("--attackers", type=int, default=4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument(
        "--policy", type=Path, default=Path("experiments/lab/rehearsal_policy.yaml"), help="its own"
    )
    p.add_argument("--no-attach", action="store_true", help="only make the run")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        code: int = args.function(args)
        return code
    except ConfigError as exc:
        sys.stderr.write(f"delora-bridge: {exc}\n")
        return 2
    except RefusedError as exc:
        sys.stderr.write(f"delora-bridge: the contract refused: {exc}\n")
        return 1
    except (CommandError, *PROBLEMS) as exc:
        sys.stderr.write(f"delora-bridge: {exc}\n")
        return 1
    except SQLAlchemyError as exc:  # its text may hold the database's address
        sys.stderr.write(f"delora-bridge: the database does not answer ({type(exc).__name__})\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
