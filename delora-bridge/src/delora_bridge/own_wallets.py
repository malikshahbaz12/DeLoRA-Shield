"""Rounds whose nodes hold their own wallets (ADR-025).

For such a run the bridge signs nothing in a node's name. It opens each round on the chain while the
live round is open, watches who commits and reveals, has the round judged once the reveals are in,
and then the ordinary ``Settler`` reports or finalises it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select

from delora_api.db.models import ChainRound, LiveNode, LiveRun
from delora_api.live import wallets as live_wallets
from delora_api.live.service import LiveService, experiment_id, policy_path, round_name
from delora_api.settings import Settings
from delora_bridge.keys import Keyring
from delora_bridge.records import NOT_JUDGED, Records, StepKey
from delora_bridge.sender import Sender, Want
from delora_bridge.settings import BridgeSettings
from delora_bridge.state_machine import Participant, Phase, Settler, Wallet
from delora_common.logging_utils import get_logger
from delora_common.node_wallet import round_name_on_chain
from delora_common.policy import load_policy, policy_hash

log = get_logger("bridge.own_wallets")


@dataclass(frozen=True)
class _Live:
    id: str
    chain_id: str
    status: str
    current: int
    min_nodes: int
    policy_file: str
    commit_seconds: int
    reveal_seconds: int
    #: a judging that failed waits for a person, and is not started again and again
    error: str | None
    #: node -> address, of the nodes whose key is valid
    nodes: dict[str, str]


class OwnWallets:
    def __init__(
        self,
        api: Settings,
        settings: BridgeSettings,
        records: Records,
        settler: Settler,
        sender: Sender,
        keys: Keyring,
        moved: Callable[[], None],
    ) -> None:
        self.api, self.settings, self.records = api, settings, records
        self.settler, self.sender, self.keys = settler, sender, keys
        self.moved = moved
        self.live = LiveService(api, records.db)

    def cycle(self) -> None:
        off = self.records.detached()
        for run in self._runs():
            if run.chain_id in off:
                continue
            self.records.attach(run.chain_id, "auto")
            self.records.add_wallets(run.chain_id, run.nodes)
            if run.status == "open":
                self._open_round(run)
            elif run.status in ("stopped", "failed"):
                self._tidy(run)

    def _runs(self) -> list[_Live]:
        with self.records.db.session() as s:
            rows = s.scalars(
                select(LiveRun)
                .where(LiveRun.own_wallets.is_(True), LiveRun.deployment_id == self.records.id)
                .order_by(LiveRun.created_utc, LiveRun.id)
            ).all()
            out = []
            for r in rows:
                nodes = s.execute(
                    select(LiveNode.node_id, LiveNode.address).where(
                        LiveNode.run_id == r.id,
                        LiveNode.revoked_utc.is_(None),
                        LiveNode.address.is_not(None),
                    )
                )
                out.append(
                    _Live(
                        r.id,
                        experiment_id(r.id),
                        r.status,
                        r.current_round,
                        r.min_nodes,
                        r.policy_file,
                        r.commit_seconds or self.settings.COMMIT_SECONDS,
                        r.reveal_seconds or self.settings.REVEAL_SECONDS,
                        r.error,
                        {n: str(a) for n, a in nodes},
                    )
                )
            return out

    # ------------------------------------------------------------- the open round
    def _open_round(self, run: _Live) -> None:
        round_id = round_name(run.current)
        row = self.records.round(run.chain_id, round_id)
        if row is None or row.chain_round_id is None:
            self._start(run, round_id, row)
            return
        if run.error is not None:
            return
        number = row.chain_round_id
        chain = self.settler.round_on_chain(number)
        status = {n: self.settler.participant(number, Wallet(a)) for n, a in run.nodes.items()}
        committed = [n for n, st in status.items() if st is not Participant.NONE]
        revealed = [n for n, st in status.items() if st is Participant.REVEALED]
        now = self.settler.client.now()
        if now <= chain.commit_deadline:
            # only a local chain's clock may be moved, and only when nobody is still training
            if self.settings.FAST_FORWARD and run.nodes and len(committed) == len(run.nodes):
                self.settler.client.move_clock(chain.commit_deadline + 1)
                self.moved()
            return
        if now <= chain.reveal_deadline and (not committed or len(revealed) < len(committed)):
            return
        if not self._events_are_in(run, round_id, revealed):
            return
        if not revealed:
            self.live.nobody_revealed(run.id, run.current)
        elif self.live.judge_revealed(run.id, run.current):
            log.info(
                "round is judged",
                extra={"run_id": run.chain_id, "round": round_id, "revealed": len(revealed)},
            )

    def _events_are_in(self, run: _Live, round_id: str, revealed: list[str]) -> bool:
        """The judge reads the reveals from the confirmed events, so they have to be there."""
        with self.records.db.session() as s:
            row = s.get(LiveRun, run.id)
            assert row is not None
            view = live_wallets.view(s, row, run.chain_id, round_id)
        return view is not None and {run.nodes[n] for n in revealed} <= set(view.revealed)

    def _start(self, run: _Live, round_id: str, row: ChainRound | None) -> None:
        if row is None:
            ready = sum(self.settler.may_take_part(Wallet(a)) for a in run.nodes.values())
            if ready < run.min_nodes:
                return  # the console shows who still has to pay in
            if self.settings.FAST_FORWARD and self.records.open_runs():
                return  # moving the clock for an older round would end this one's window
            policy = load_policy(policy_path(self.api, run.policy_file))
            name = round_name_on_chain(run.chain_id, round_id, policy_hash(policy))
            row = self.records.announce_open(run.chain_id, round_id, name)
        name = row.model_version
        batch = self.sender.run(
            [
                Want(
                    StepKey(run.chain_id, round_id, "start_round"),
                    self.keys.operator,
                    done=lambda: self.settler.number_of(name) is not None,
                    function=self.settler.client.coordinator.startNewRound(
                        name, run.commit_seconds, run.reveal_seconds
                    ),
                )
            ]
        )
        if batch.parked:
            self.records.set_problem(
                run.chain_id, f"{round_id}: {next(iter(batch.parked.values()))}"
            )
        elif batch.settled and (number := self.settler.number_of(name)) is not None:
            self.records.update_round(row.id, chain_round_id=number, status="open")
            self.records.set_problem(run.chain_id, None)

    # ------------------------------------------------------------- a round that is never judged
    def _tidy(self, run: _Live) -> None:
        """The run was stopped while a round was open. Close it, or its stakes stay locked until
        the report window is over."""
        for row in self.records.rounds(run.chain_id):
            if row.verdict_table != NOT_JUDGED or row.status == "settled":
                continue
            if run.status == "stopped" and (self.live.folder(run.id) / row.round_id).is_dir():
                continue  # stopped while it was judged: its verdicts still come, and are settled
            if row.chain_round_id is None:
                self.records.update_round(row.id, status="settled", outcome="clean")
                continue
            chain = self.settler.round_on_chain(row.chain_round_id)
            if chain.phase is not Phase.FINALIZED:
                if self.settler.client.now() <= chain.reveal_deadline:
                    if not self.settings.FAST_FORWARD:
                        continue
                    self.settler.client.move_clock(chain.reveal_deadline + 1)
                if not self.settler.finalize_empty(row):
                    continue
            self.settler.close(row, row.chain_round_id)
