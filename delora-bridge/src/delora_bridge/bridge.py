"""The running bridge: one process that settles the finished rounds of the attached runs.

It reads RUNS_DIR and shares the database with the API, which shows what it does. It serves no HTTP
and changes nothing that the firewall wrote. Stopping it at any moment is safe: what was sent is
written down, and the chain says what was done.

One bridge works at a time. The others wait for the ``slot``, because two processes with the same
keys would take each other's transaction numbers.
"""

from __future__ import annotations

import os
import secrets
import socket
import threading
import time
from typing import Any

from eth_account.signers.local import LocalAccount
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from delora_api.chain import NETWORKS
from delora_api.db import Database, migrate, utcnow
from delora_api.db.models import ChainAttachment, ChainBridge, ChainStep
from delora_api.settings import Settings
from delora_bridge.chain_client import (
    ChainClient,
    ChainDownError,
    ChainReplacedError,
    Deployment,
    NodeError,
    RefusedError,
)
from delora_bridge.indexer import Indexer
from delora_bridge.keys import Keyring, service_keys
from delora_bridge.own_wallets import OwnWallets
from delora_bridge.records import STATUS_CHANGED, Records, announce
from delora_bridge.sender import Sender
from delora_bridge.settings import BridgeSettings, ConfigError
from delora_bridge.state_machine import OtherSeedError, Settler, addresses
from delora_bridge.store import Library, make_store
from delora_bridge.verdicts import NotReadableError, Rounds
from delora_common.logging_utils import get_logger, log_context

log = get_logger("bridge")

SLOT = "main"
HEARTBEAT_S = 5.0
#: A bridge without a heartbeat for this long is gone, and another one takes its place.
STALE_S = 30.0
MAX_WAIT_S = 30.0
#: The console counts down with the chain's clock; tell it when that clock was moved.
CLOCK_MOVED_S = 3.0

OPERATOR_STEPS = {
    "send_gas",
    "send_stake",
    "start_round",
    "seal",
    "mark_unrevealed",
    "finalize",
    "execute",
    "cancel_appeal",
}


class LostSlotError(RuntimeError):
    """Another bridge took over while this one stood still (a sleeping laptop)."""


def process_is_gone(hostname: str, pid: int) -> bool:
    """Whether the process that held the slot is certainly dead: it ran on this computer and is not
    there any more. A restarted container has the same name and the same number as before."""
    if hostname != socket.gethostname():
        return False
    if pid == os.getpid():
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def alive(row: ChainBridge) -> bool:
    if row.stopped_utc is not None or process_is_gone(row.hostname, row.pid):
        return False
    return (utcnow() - row.heartbeat_utc).total_seconds() < STALE_S


def running_bridge(db: Database) -> ChainBridge | None:
    """The bridge that works now, if there is one."""
    with db.session() as s:
        row = s.scalars(select(ChainBridge).where(ChainBridge.slot == SLOT)).one_or_none()
    return row if row is not None and alive(row) else None


def database_ready(api: Settings, db: Database) -> None:
    """The bridge's tables exist: made here in local mode, by `db upgrade` on a server."""
    if migrate.is_current(db.url):
        return
    if api.MODE == "server":
        raise ConfigError(
            "the database's tables are not up to date: run `python -m delora_api db upgrade`"
        )
    migrate.upgrade(db.url)


def check_roles(deployment: Deployment, keys: Keyring) -> None:
    """The contracts must have been deployed with these keys' addresses."""
    for role, account in (("operator", keys.operator), ("reporter", keys.reporter)):
        if role == "reporter" and deployment.council is not None:
            continue  # the validators sign the reports; this key only pays for sending them
        if deployment.roles[role] != account.address:
            raise ConfigError(
                f"the contracts' {role} is {deployment.roles[role]}, but the key belongs to"
                f" {account.address}"
            )


def signer_of(step: ChainStep, keys: Keyring) -> LocalAccount | None:
    """The key that signed a step, to send it again with a higher fee."""
    if step.step in OPERATOR_STEPS:
        return keys.operator
    if step.step == "report":
        return keys.reporter
    return keys.client(step.run_id, step.client_id) if step.client_id else None


class Bridge:
    def __init__(self, settings: BridgeSettings, api: Settings) -> None:
        self.settings = settings
        self.api = api
        self.db = Database(api.DATABASE_URL)
        self.id = f"{socket.gethostname()}-{os.getpid()}-{secrets.token_hex(3)}"[:64]
        self.stop = threading.Event()
        self._stop_requested = False
        self._lost_slot = False
        self.rounds = Rounds(api)
        #: chain time before which a round need not be looked at
        self._until: dict[tuple[str, str], int] = {}
        self._offset: float | None = None

    # ------------------------------------------------------------- life
    def request_stop(self) -> None:
        """For signal handlers: sets a plain flag and takes no lock (as in ``delora_worker``)."""
        self._stop_requested = True

    def run(self) -> None:
        """Work until ``request_stop``. ``ConfigError`` when it cannot begin."""
        database_ready(self.api, self.db)
        self.keys = service_keys(self.settings)
        self.library = Library(self.db, make_store(self.settings))
        beat = threading.Thread(target=self._beat, name="heartbeat", daemon=True)
        beat.start()
        try:
            if self._claim():
                self._work()
        finally:
            self.stop.set()
            self._release()
            beat.join(timeout=5)
            log.info("bridge stopped", extra={"bridge": self.id})
        if self._lost_slot:
            raise LostSlotError("another bridge has taken over")

    def _claim(self) -> bool:
        """Take the slot, or wait until the bridge that holds it is gone."""
        told = False
        while not self.stop.is_set():
            try:
                with self.db.session() as s:
                    holder = s.scalars(
                        select(ChainBridge).where(ChainBridge.slot == SLOT)
                    ).one_or_none()
                    if holder is None or not alive(holder):
                        if holder is not None:
                            holder.slot, holder.state = None, "stopped"
                            holder.stopped_utc = holder.stopped_utc or utcnow()
                            s.flush()
                        s.add(
                            ChainBridge(
                                id=self.id,
                                slot=SLOT,
                                hostname=socket.gethostname(),
                                pid=os.getpid(),
                                state="starting",
                                settings=self.settings.public(),
                            )
                        )
                        s.flush()
                        self._announce_status(s)
                        break
                if not told:
                    log.warning(
                        "another bridge is running; waiting until it stops",
                        extra={"host": holder.hostname, "pid": holder.pid},
                    )
                    told = True
            except IntegrityError:
                pass  # another one took the slot at the same moment
            self.stop.wait(1.0)
        else:
            return False
        log.info(
            "bridge started",
            extra={"bridge": self.id, "rpc": self.settings.rpc_host, **self.settings.public()},
        )
        return True

    def _release(self) -> None:
        try:
            with self.db.session() as s:
                row = s.get(ChainBridge, self.id)
                if row is not None and row.stopped_utc is None:
                    row.slot, row.state, row.message = None, "stopped", None
                    row.stopped_utc = utcnow()
                    self._announce_status(s)
        except SQLAlchemyError:
            log.warning("could not say goodbye: the database does not answer")

    def _beat(self) -> None:
        """Keep the heartbeat, and turn a stop signal into the event that all waits look at."""
        last = time.monotonic()
        while not self.stop.wait(0.2):
            if self._stop_requested:
                self.stop.set()
            elif time.monotonic() - last >= HEARTBEAT_S:
                last = time.monotonic()
                try:
                    with self.db.session() as s:
                        mine = (ChainBridge.id == self.id, ChainBridge.slot == SLOT)
                        held = s.scalar(select(ChainBridge.id).where(*mine))
                        s.execute(update(ChainBridge).where(*mine).values(heartbeat_utc=utcnow()))
                        there = s.get(ChainBridge, self.id) is not None
                except SQLAlchemyError:
                    log.warning("heartbeat failed: the database does not answer")
                    continue
                if there and held is None:
                    log.error("another bridge has taken over; stopping")
                    self._lost_slot = True
                    self.stop.set()

    # ------------------------------------------------------------- work
    def _work(self) -> None:
        """Connect and go round. An outage is waited out; what it interrupted is found again."""
        connected, wait = False, 1.0
        while not self.stop.is_set():
            try:
                self._connect()
                connected = True
                while not self.stop.is_set():
                    self._cycle()
                    wait = 1.0
                    self.stop.wait(self.settings.POLL_S)
            except ConfigError as exc:
                if not connected:
                    raise
                self._say("starting", str(exc))
            except ChainReplacedError as exc:
                self._say("starting", str(exc))
            except (ChainDownError, NodeError, RefusedError) as exc:
                self._say("chain_down", str(exc))
            except SQLAlchemyError as exc:
                log.warning("the database does not answer", extra={"error": type(exc).__name__})
            self.stop.wait(wait)
            wait = min(MAX_WAIT_S, wait * 2)

    def _connect(self) -> None:
        self.client = ChainClient(self.settings)
        deployment = self.client.connect()
        check_roles(deployment, self.keys)
        self.records = Records(self.db, deployment)
        self.first_seen = self.records.seen()
        self.indexer = Indexer(self.client, self.records, self.settings.confirmations)
        self.sender = Sender(
            self.client,
            self.records,
            self.settings,
            self.stop,
            moved=self._look_at_chain,
            account_of=lambda step: signer_of(step, self.keys),
        )
        self.settler = Settler(
            self.client,
            self.records,
            self.sender,
            self.keys,
            self.settings,
            self.library,
            self.stop,
        )
        self.own_wallets = OwnWallets(
            self.api,
            self.settings,
            self.records,
            self.settler,
            self.sender,
            self.keys,
            self._look_at_chain,
        )
        self._until.clear()
        self._offset = None
        self._look_at_chain()
        log.info(
            "connected",
            extra={"deployment": deployment.id, "chain_id": deployment.chain_id},
        )

    def _cycle(self) -> None:
        self.client.check_same_chain()
        self.records.seen()
        self._look_at_chain()
        self.own_wallets.cycle()
        self._attach_new_runs()
        self._settle_runs()

    def _look_at_chain(self) -> None:
        """Copy new events and note the chain's time, so that the console shows them now."""
        self.indexer.poll()
        self._say(
            "running",
            block_number=self.client.head(),
            offset=float(self.client.now() - time.time()),
        )

    # ------------------------------------------------------------- runs
    def _attach_new_runs(self) -> None:
        """AUTO_ATTACH: take a run once one of its rounds finishes, from that round on."""
        if self.settings.AUTO_ATTACH == "off":
            return
        since = self.first_seen.timestamp()
        known = self.records.known_runs()
        for run_id in self.rounds.runs():
            if run_id in known:
                continue
            finished = self.rounds.finished(run_id)
            if not finished or self.rounds.finished_at(run_id, finished[-1]) < since:
                continue
            if self.settings.AUTO_ATTACH == "live" and not self.rounds.is_live(run_id):
                continue
            first = next(r for r in finished if self.rounds.finished_at(run_id, r) >= since)
            if self.records.attach(run_id, "auto", first):
                log.info("run attached", extra={"run_id": run_id, "first_round": first})

    def _settle_runs(self) -> None:
        attached = self.records.attachments()
        if self.settings.FAST_FORWARD:
            # Moving the clock for one round would end the windows of another one that is open.
            open_ = self.records.open_runs()
            attached = [a for a in attached if a.run_id in open_][:1] or attached
        for a in attached:
            if self.stop.is_set():
                return
            with log_context(run_id=a.run_id):
                self._settle_run(a)
            if self.settings.FAST_FORWARD and a.run_id in self.records.open_runs():
                return

    def _settle_run(self, a: ChainAttachment) -> None:
        """The run's finished rounds in order, up to the first that has to wait. Rounds whose nodes
        sign themselves do not wait for each other (ADR-025): a dispute takes days, and the time to
        report the next round would run out meanwhile."""
        independent = self.records.own_wallets(a.run_id) is not None
        if not self.rounds.exists(a.run_id):
            self.records.set_problem(a.run_id, "the run's files are not in RUNS_DIR")
            return
        states = self.records.round_states(a.run_id)
        for round_id in self.rounds.finished(a.run_id):
            state = states.get(round_id)
            if state == "settled" or (a.first_round and round_id < a.first_round):
                continue
            if state == "failed" and independent:
                continue
            if state == "failed":
                return  # a person looks at it; the rounds after it wait
            until = self._until.get((a.run_id, round_id))
            if until is not None and self.client.now() < until:
                if independent:
                    continue
                return
            try:
                facts = self.rounds.facts(a.run_id, round_id)
                taking_part = [c.client_id for c in facts.clients if c.takes_part]
                addresses(self.records, self.keys, a.run_id, taking_part)
            except (NotReadableError, OtherSeedError) as exc:
                self.records.set_problem(a.run_id, f"{round_id}: {exc}")
                return
            self.records.set_problem(a.run_id, None)
            standing = self.settler.settle(facts)
            self._until.pop((a.run_id, round_id), None)
            if standing.state != "settled":
                if standing.until is not None:
                    self._until[(a.run_id, round_id)] = standing.until
                if independent:
                    continue
                return
            if self.stop.is_set():
                return

    # ------------------------------------------------------------- what the console shows
    def _say(
        self,
        state: str,
        message: str | None = None,
        *,
        block_number: int | None = None,
        offset: float | None = None,
    ) -> None:
        """Write the bridge's own line. The consoles are told when something in it changed."""
        deployment = self.records.id if hasattr(self, "records") else None
        jumped = offset is not None and (
            self._offset is None or abs(offset - self._offset) > CLOCK_MOVED_S
        )
        try:
            with self.db.session() as s:
                row = s.get(ChainBridge, self.id)
                if row is None:
                    return
                changed = (
                    row.state != state
                    or row.message != message
                    or row.deployment_id != deployment
                    or jumped
                )
                if message is not None and row.message != message:
                    log.warning("waiting", extra={"state": state, "reason": message})
                row.state, row.message, row.deployment_id = state, message, deployment
                if block_number is not None:
                    row.block_number = block_number
                if jumped:
                    row.clock_offset_s = round(offset or 0.0, 1)
                if changed:
                    self._announce_status(s)
        except SQLAlchemyError as exc:
            log.warning("the database does not answer", extra={"error": type(exc).__name__})
            return
        if jumped:
            self._offset = offset

    def _announce_status(self, s: Any) -> None:
        chain_id = self.settings.CHAIN_ID
        announce(
            s, STATUS_CHANGED, None, None, {"mode": NETWORKS[chain_id][0], "chain_id": chain_id}
        )
