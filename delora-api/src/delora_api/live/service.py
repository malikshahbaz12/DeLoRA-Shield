"""Live runs over the database and ``runs/live`` (ADR-023).

States of a run::

    preparing --(worker: model, head, adapter)--> open
    open --(every node sent, or the operator)--> judging --(worker)--> open (next round) | finished
    preparing | open | judging --stop--> stopped;   preparing --(error)--> failed

``receive`` and ``close`` both begin with one conditional UPDATE of the run's row. It takes the
row's lock in PostgreSQL and the write lock in SQLite, so an update either belongs to the round that
is judged or is refused, and never arrives in between.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import secrets
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from delora_api import service as runs_service
from delora_api import settlement
from delora_api.db import Database
from delora_api.db import queue as q
from delora_api.db.coltypes import iso
from delora_api.db.engine import utcnow
from delora_api.db.models import Job, LiveNode, LiveRun, LiveUpdate
from delora_api.inputs import MAX_SAMPLES
from delora_api.live import models as lm
from delora_api.live import wallets
from delora_api.problems import ProblemError
from delora_api.schemas import ModelSource
from delora_api.settings import Settings
from delora_common.artifacts import ArtifactError, read_metadata
from delora_common.hosts import gpu_refusal, live_training_available
from delora_common.policy import FirewallPolicy, load_policy

KIND = "live"
LIVE_DIR = "live"
MODEL_DIR = "_model"
INCOMING_DIR = "_incoming"
HEAD, TASK = "head.safetensors", "task.json"
STARTED_FROM, PROGRESS = "global_in.safetensors", "live_progress.json"
RUNNING = ("preparing", "open", "judging")
KEY_PREFIX = "dsn_"
#: last_seen is written at most this often, so asking for the task does not each time cost a write
TOUCH_EVERY = dt.timedelta(seconds=10)
log = logging.getLogger("delora.api.live")


def round_name(r: int) -> str:
    return f"round-{r:03d}"


def experiment_id(run_id: str) -> str:
    return f"{LIVE_DIR}--{run_id}"


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def slot(run_id: str) -> str:
    return f"{KIND}:{run_id}"


def policy_path(settings: Settings, name: str) -> Path:
    return (settings.policies_root() / Path(name).name).resolve()


def write_json(path: Path, doc: Any) -> None:
    """In one step, so that a reader never sees half of it."""
    tmp = path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    tmp.replace(path)


@dataclass(frozen=True)
class NodeIdentity:
    """Who holds the key of a request."""

    run_id: str
    node_id: str


class LiveService:
    def __init__(
        self, settings: Settings, db: Database, *, ready: Callable[[], None] = lambda: None
    ) -> None:
        self.settings = settings
        self.db = db
        self._ready = ready

    def _on(self) -> None:
        if not self.settings.LIVE_ENABLED:
            raise ProblemError(
                403,
                "live-disabled",
                "live runs are off on this server; start it with DELORA_LIVE_ENABLED=1",
            )
        self._ready()

    def folder(self, run_id: str) -> Path:
        return self.settings.runs_root() / LIVE_DIR / run_id

    # ------------------------------------------------------------------ policy

    def _policy_for(self, model: str) -> tuple[str, FirewallPolicy]:
        """The active policy when it is for this model, otherwise the model's own file."""
        for name in (self.settings.ACTIVE_POLICY, f"{model}.yaml"):
            try:
                policy = load_policy(policy_path(self.settings, name))
            except (OSError, ValueError):
                continue
            if policy.model == model:
                return Path(name).name, policy
        raise ProblemError(
            409, "no-policy-for-model", f"no firewall policy in the policies folder is for {model}"
        )

    # ------------------------------------------------------------------ reads

    def _run(self, s: Session, run_id: str) -> LiveRun:
        run = s.get(LiveRun, run_id)
        if run is None:
            raise ProblemError(404, "unknown-live-run", f"no live run '{run_id[:36]}'")
        return run

    def _sent(self, s: Session, run: LiveRun) -> dict[str, LiveUpdate]:
        rows = s.scalars(
            select(LiveUpdate).where(
                LiveUpdate.run_id == run.id, LiveUpdate.round_index == run.current_round
            )
        )
        return {u.node_id: u for u in rows}

    def _lost_job(self, s: Session, run: LiveRun) -> str | None:
        """Why a run that waits for the worker waits for nothing: its job ended without it."""
        if run.status not in ("preparing", "judging") or run.job_id is None:
            return None
        job = s.get(Job, run.job_id)
        if job is None or job.status in q.ACTIVE:
            return None
        return job.error or "the worker stopped during this step; start it again"

    def _chain(self, s: Session, run: LiveRun) -> wallets.ChainView | None:
        return wallets.view(s, run, experiment_id(run.id), round_name(run.current_round))

    @staticmethod
    def _wallet(v: wallets.ChainView, address: str | None) -> lm.NodeWallet:
        state: lm.WalletState
        stake = v.stakes.get(address or "", 0)
        if address is None:
            state = "none"
        elif address in v.slashed:
            state = "slashed"
        elif address in v.states:
            state = v.states[address]  # type: ignore[assignment]
        else:
            state = "ready" if stake >= v.minimum else "unstaked"
        return lm.NodeWallet(
            address=address, stake=None if address is None else settlement.dlora(stake), state=state
        )

    @staticmethod
    def _live_chain(v: wallets.ChainView) -> lm.LiveChain:
        r, states = v.round, list(v.states.values())
        return lm.LiveChain(
            chain_id=v.deployment.chain_id,
            coordinator=v.deployment.contracts[wallets.COORDINATOR],
            minimum_stake=settlement.dlora(v.minimum),
            number=r.chain_round_id if r else None,
            commit_deadline_utc=iso(r.commit_deadline_utc) if r else None,
            reveal_deadline_utc=iso(r.reveal_deadline_utc) if r else None,
            ready=sum(n >= v.minimum and a not in v.slashed for a, n in v.stakes.items()),
            committed=len(states),
            revealed=states.count("revealed"),
        )

    def _summary(self, s: Session, run: LiveRun) -> dict[str, Any]:
        view = self._chain(s, run)
        nodes = s.scalar(
            select(func.count())
            .select_from(LiveNode)
            .where(LiveNode.run_id == run.id, LiveNode.revoked_utc.is_(None))
        )
        try:
            policy = load_policy(policy_path(self.settings, run.policy_file))
            version, detects = policy.version, runs_service.can_quarantine(policy)
        except (OSError, ValueError):
            version, detects = "unreadable", False
        return {
            "id": run.id,
            "name": run.name,
            "model": run.model,
            "status": run.status,
            "experiment_id": experiment_id(run.id),
            "rounds": run.rounds,
            "current_round": run.current_round,
            "min_nodes": run.min_nodes,
            "close_when_all_sent": run.close_when_all_sent,
            "nodes": int(nodes or 0),
            "sent": len(self._sent(s, run)),
            "policy_version": version,
            "detects": detects,
            "own_wallets": run.own_wallets,
            "chain": self._live_chain(view) if view is not None else None,
            "error": run.error or self._lost_job(s, run),
            "created_utc": iso(run.created_utc) or "",
            "updated_utc": iso(run.updated_utc) or "",
        }

    def list_runs(self) -> lm.LiveRunList:
        self._on()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            runs = s.scalars(select(LiveRun).order_by(LiveRun.created_utc.desc(), LiveRun.id))
            return lm.LiveRunList(
                items=[lm.LiveRunSummary.model_validate(self._summary(s, r)) for r in runs]
            )

    def get_run(self, run_id: str) -> lm.LiveRunDetail:
        self._on()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            run = self._run(s, run_id)
            sent = self._sent(s, run)
            counts: dict[str, int] = {
                node: int(n)
                for node, n in s.execute(
                    select(LiveUpdate.node_id, func.count())
                    .where(LiveUpdate.run_id == run.id)
                    .group_by(LiveUpdate.node_id)
                )
            }
            nodes = s.scalars(
                select(LiveNode).where(LiveNode.run_id == run.id).order_by(LiveNode.node_id)
            )
            items = []
            view = self._chain(s, run)
            for n in nodes:
                u = sent.get(n.node_id)
                items.append(
                    lm.LiveNodeOut(
                        node_id=n.node_id,
                        created_utc=iso(n.created_utc) or "",
                        last_seen_utc=iso(n.last_seen_utc),
                        revoked=n.revoked_utc is not None,
                        sent=u is not None,
                        received_utc=iso(u.received_utc) if u else None,
                        n_samples=u.n_samples if u else None,
                        train_seconds=u.seconds if u else None,
                        update_sha256=u.sha256 if u else None,
                        rounds_sent=counts.get(n.node_id, 0),
                        wallet=self._wallet(view, n.address) if view is not None else None,
                    )
                )
            return lm.LiveRunDetail.model_validate({**self._summary(s, run), "items": items})

    # ------------------------------------------------------------------ what an operator does

    def create_run(self, body: lm.LiveRunIn, user_id: str | None) -> lm.LiveRunDetail:
        self._on()
        if not live_training_available(body.model):
            raise ProblemError(422, "model-needs-gpu", gpu_refusal(body.model))
        name, policy = self._policy_for(body.model)
        least = policy.stage1.min_clients
        wanted = body.min_nodes if body.min_nodes is not None else least
        if wanted < least:
            raise ProblemError(
                422,
                "too-few-nodes",
                f"policy {policy.version} compares nodes from {least} updates on; with fewer, an "
                "update would only be checked for its format and then merged",
            )
        deployment = self._contracts() if body.own_wallets else None
        run_id = uuid.uuid4().hex[:16]
        with self.db.session() as s:
            s.add(
                LiveRun(
                    id=run_id,
                    name=body.name.strip() or run_id,
                    model=body.model,
                    status="preparing",
                    policy_file=name,
                    rounds=body.rounds,
                    current_round=0,
                    min_nodes=wanted,
                    close_when_all_sent=body.close_when_all_sent,
                    own_wallets=body.own_wallets,
                    deployment_id=deployment,
                    commit_seconds=body.commit_minutes * 60 if body.own_wallets else None,
                    reveal_seconds=body.reveal_minutes * 60 if body.own_wallets else None,
                    created_by=user_id,
                )
            )
        self._queue(run_id, "prepare", "preparing")
        return self.get_run(run_id)

    def _contracts(self) -> str:
        """The contracts of a run whose nodes hold wallets: those of the bridge that runs now."""
        deployment, bridge = settlement.latest(self.db), settlement.bridge(self.db)
        if deployment is None or bridge is None or bridge.state != "running":
            raise ProblemError(
                409,
                "no-bridge",
                "nodes with their own wallets need a running bridge that has reached the contracts; "
                "start it with `python -m delora_bridge run`",
            )
        return deployment.id

    def add_node(self, run_id: str, body: lm.LiveNodeIn) -> lm.LiveNodeKey:
        self._on()
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        try:
            with self.db.session() as s:
                run = self._run(s, run_id)
                if run.status not in RUNNING:
                    raise ProblemError(409, "live-run-ended", f"this run is {run.status}")
                taken = s.scalars(select(LiveNode.node_id).where(LiveNode.run_id == run_id)).all()
                if body.node_id.lower() in {t.lower() for t in taken}:
                    raise ProblemError(
                        409, "node-exists", f"this run already has a node '{body.node_id}'"
                    )
                if len(taken) >= lm.MAX_NODES:
                    raise ProblemError(409, "too-many-nodes", f"at most {lm.MAX_NODES} nodes")
                s.add(LiveNode(run_id=run_id, node_id=body.node_id, key_sha256=key_hash(key)))
        except IntegrityError:  # added at the same moment by somebody else
            raise ProblemError(
                409, "node-exists", f"this run already has a node '{body.node_id}'"
            ) from None
        self._write_progress(run_id)
        return lm.LiveNodeKey(id=body.node_id, run_id=run_id, key=key)

    def revoke_node(self, run_id: str, node_id: str) -> lm.LiveRunDetail:
        """Withdraw a key. The node's update leaves the round that is open; judged rounds stay."""
        self._on()
        with self.db.session() as s:
            run = self._run(s, run_id)
            node = s.scalar(
                select(LiveNode).where(LiveNode.run_id == run_id, LiveNode.node_id == node_id)
            )
            if node is None:
                raise ProblemError(404, "unknown-node", f"no node '{node_id[:64]}' in this run")
            if node.revoked_utc is None:
                node.revoked_utc = utcnow()
                s.flush()
            if self._hold_open(s, run_id, run.current_round):
                s.execute(
                    delete(LiveUpdate).where(
                        LiveUpdate.run_id == run_id,
                        LiveUpdate.round_index == run.current_round,
                        LiveUpdate.node_id == node_id,
                    )
                )
                self._update_file(run_id, run.current_round, node_id).unlink(missing_ok=True)
        self._write_progress(run_id)
        self._close_if_complete(run_id)
        return self.get_run(run_id)

    def close_round(self, run_id: str) -> lm.LiveRunDetail:
        """Judge the open round now, without waiting for the other nodes. Also starts a step again
        whose worker stopped."""
        self._on()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            run = self._run(s, run_id)
            lost, status = self._lost_job(s, run) is not None, run.status
            sent, least = len(self._sent(s, run)), run.min_nodes
            on_chain = run.own_wallets and run.error is None
        if lost:
            self._queue(run_id, "prepare" if status == "preparing" else "judge", status)
            return self.get_run(run_id)
        if status != "open":
            raise ProblemError(409, "round-not-open", f"no round is open: the run is {status}")
        if on_chain:
            raise ProblemError(
                409,
                "chain-closes-round",
                "this round is closed by its windows on the chain: nodes first commit and reveal",
            )
        if sent < least:
            raise ProblemError(
                409,
                "too-few-updates",
                f"{sent} of at least {least} updates have arrived; with fewer, the firewall cannot "
                "compare the nodes with each other",
            )
        if not self._queue(run_id, "judge", "open"):
            raise ProblemError(409, "round-not-open", "the round was closed a moment ago")
        return self.get_run(run_id)

    def stop_run(self, run_id: str) -> lm.LiveRunDetail:
        """End the run. A round that is open was never judged, so it goes; a round that is being
        judged is finished first."""
        self._on()
        with self.db.session() as s:
            r = self._run(s, run_id).current_round
            was_open = self._hold_open(s, run_id, r)
            s.execute(
                update(LiveRun)
                .where(LiveRun.id == run_id, LiveRun.status.in_(RUNNING))
                .values(status="stopped", updated_utc=utcnow())
                .execution_options(synchronize_session=False)
            )
            if was_open:
                s.execute(
                    delete(LiveUpdate).where(
                        LiveUpdate.run_id == run_id, LiveUpdate.round_index == r
                    )
                )
        if was_open:
            shutil.rmtree(self.folder(run_id) / round_name(r), ignore_errors=True)
        return self.get_run(run_id)

    # ------------------------------------------------------------------ closing a round

    def _hold_open(self, s: Session, run_id: str, round_index: int) -> bool:
        """Lock the run's row while its round is open; False when it is not."""
        res = s.execute(
            update(LiveRun)
            .where(
                LiveRun.id == run_id,
                LiveRun.status == "open",
                LiveRun.current_round == round_index,
            )
            .values(updated_utc=utcnow())
            .execution_options(synchronize_session=False)
        )
        return bool(res.rowcount == 1)  # type: ignore[attr-defined]

    def _queue(self, run_id: str, action: str, from_status: str) -> bool:
        """Give the worker the next step. False when the run was no longer in ``from_status``."""
        job_id = f"live-{run_id}-{action}-{uuid.uuid4().hex[:6]}"
        during = "preparing" if action == "prepare" else "judging"
        # job_id is empty until the job exists, so nobody takes the last step's job for this one's
        if not self._move(run_id, from_status, status=during, error=None, job_id=None):
            return False
        try:
            q.enqueue(
                self.db, job_id, KIND, {"run_id": run_id, "action": action}, slot=slot(run_id)
            )
        except q.SlotBusyError as busy:  # a step of this run is already under way
            self._move(run_id, during, status=from_status, job_id=busy.job_id)
            return False
        self._move(run_id, None, job_id=job_id)
        return True

    def _move(self, run_id: str, from_status: str | None, **values: Any) -> bool:
        with self.db.session() as s:
            where = [LiveRun.id == run_id]
            if from_status is not None:
                where.append(LiveRun.status == from_status)
            res = s.execute(
                update(LiveRun)
                .where(*where)
                .values(updated_utc=utcnow(), **values)
                .execution_options(synchronize_session=False)
            )
            return bool(res.rowcount == 1)  # type: ignore[attr-defined]

    def _close_if_complete(self, run_id: str) -> None:
        with self.db.session() as s:
            run = self._run(s, run_id)
            if run.status != "open" or not run.close_when_all_sent or run.own_wallets:
                return
            active = set(
                s.scalars(
                    select(LiveNode.node_id).where(
                        LiveNode.run_id == run_id, LiveNode.revoked_utc.is_(None)
                    )
                )
            )
            sent = set(self._sent(s, run))
            complete = active <= sent and len(sent) >= run.min_nodes
        if complete:
            self._queue(run_id, "judge", "open")

    # ------------------------------------------------------------------ what the bridge does (ADR-025)

    def judge_revealed(self, run_id: str, round_index: int) -> bool:
        """All who committed have revealed, or the time to reveal is over: judge the round.
        Called by the bridge, which shares the database. False when that was done already."""
        with self.db.session() as s:
            run = self._run(s, run_id)
            if run.status != "open" or run.current_round != round_index or run.error is not None:
                return False
        return self._queue(run_id, "judge", "open")

    def nobody_revealed(self, run_id: str, round_index: int) -> bool:
        """There is nothing to judge: the run ends, and says why."""
        return self._move(
            run_id,
            "open",
            status="failed",
            error=f"{round_name(round_index)}: no node revealed an update on the chain in time",
        )

    # ------------------------------------------------------------------ what a node does

    def set_wallet(self, me: NodeIdentity, body: lm.NodeWalletIn) -> lm.NodeTask:
        with self.db.session() as s:
            view = self._chain(s, self._run(s, me.run_id))
        if view is None:
            raise ProblemError(409, "no-wallets", "the nodes of this run have no wallets")
        d = view.deployment
        signed_by = wallets.signer(
            d.chain_id,
            d.contracts[wallets.COORDINATOR],
            me.run_id,
            me.node_id,
            body.address,
            body.signature,
        )
        if signed_by is None or signed_by.lower() != body.address.lower():
            raise ProblemError(403, "wrong-signature", "this address did not sign for this node")
        if signed_by in d.roles.values():
            raise ProblemError(
                403, "address-of-the-operator", "the bridge's own accounts cannot take part"
            )
        try:
            with self.db.session() as s:
                if wallets.was_slashed(s, d.id, signed_by):
                    raise ProblemError(
                        403, "address-slashed", "the stake of this address was taken"
                    )
                res = s.execute(
                    update(LiveNode)
                    .where(
                        LiveNode.run_id == me.run_id,
                        LiveNode.node_id == me.node_id,
                        LiveNode.address.is_(None),
                    )
                    .values(address=signed_by, address_utc=utcnow())
                    .execution_options(synchronize_session=False)
                )
                if res.rowcount != 1:  # type: ignore[attr-defined]
                    known = s.scalar(
                        select(LiveNode.address).where(
                            LiveNode.run_id == me.run_id, LiveNode.node_id == me.node_id
                        )
                    )
                    if known != signed_by:
                        raise ProblemError(
                            409,
                            "wallet-is-set",
                            f"this node has the wallet {known}; an operator has to add a new node "
                            "for another one",
                        )
        except IntegrityError:
            raise ProblemError(
                409, "address-taken", "another node of this run has this wallet"
            ) from None
        return self.task(me)

    def node_for_key(self, key: str) -> NodeIdentity | None:
        self._on()
        now = utcnow()
        with self.db.session() as s:
            node = s.scalar(select(LiveNode).where(LiveNode.key_sha256 == key_hash(key)))
            if node is None or node.revoked_utc is not None:
                return None
            if node.last_seen_utc is None or now - node.last_seen_utc > TOUCH_EVERY:
                node.last_seen_utc = now
            return NodeIdentity(node.run_id, node.node_id)

    def _update_file(self, run_id: str, r: int, node_id: str) -> Path:
        return self.folder(run_id) / round_name(r) / "updates" / f"{node_id}.safetensors"

    def task(self, me: NodeIdentity) -> lm.NodeTask:
        with self.db.session() as s:
            run = self._run(s, me.run_id)
            status, r = run.status, run.current_round
            name, model = run.name, run.model
            sent = me.node_id in self._sent(s, run)
            view = self._chain(s, run)
            address = s.scalar(
                select(LiveNode.address).where(
                    LiveNode.run_id == me.run_id, LiveNode.node_id == me.node_id
                )
            )
        prepared: dict[str, Any] = {}
        try:
            prepared = json.loads((self.folder(me.run_id) / MODEL_DIR / TASK).read_text())
        except (OSError, ValueError):
            if status == "open":
                raise ProblemError(
                    503, "live-files-missing", "the run's files are missing"
                ) from None
        is_open = status == "open"
        return lm.NodeTask(
            run_id=me.run_id,
            run_name=name,
            node_id=me.node_id,
            status=status,  # type: ignore[arg-type]
            round_id=round_name(r) if is_open else None,
            sent=sent and is_open,
            model=ModelSource.model_validate(
                prepared.get("model")
                or {"name": model, "hf_id": model, "revision": None, "weights_sha256": None}
            ),
            labels=list(prepared.get("labels", [])),
            lora=dict(prepared.get("lora", {})),
            train=dict(prepared.get("train", {})),
            adapter=self._file(self._adapter_path(me.run_id, r)) if is_open else None,
            head=self._file(self.folder(me.run_id) / MODEL_DIR / HEAD) if is_open else None,
            max_update_bytes=self.settings.LIVE_MAX_UPDATE_BYTES,
            chain=None
            if view is None
            else lm.NodeChain(
                chain_id=view.deployment.chain_id,
                coordinator=view.deployment.contracts[wallets.COORDINATOR],
                wallet=address,
                chain_run_id=experiment_id(me.run_id),
                round_number=view.round.chain_round_id if view.round is not None else None,
            ),
        )

    def _adapter_path(self, run_id: str, r: int) -> Path:
        return self.folder(run_id) / round_name(r) / STARTED_FROM

    def _file(self, path: Path) -> lm.NodeFile | None:
        from delora_api.readers import file_sha256

        if not path.is_file():
            return None
        return lm.NodeFile(sha256=file_sha256(path), size_bytes=path.stat().st_size)

    def adapter(self, me: NodeIdentity) -> Path:
        with self.db.session() as s:
            run = self._run(s, me.run_id)
            if run.status != "open":
                raise ProblemError(
                    409, "round-not-open", f"no round is open: the run is {run.status}"
                )
            path = self._adapter_path(me.run_id, run.current_round)
        return self._existing(path)

    def head(self, me: NodeIdentity) -> Path:
        return self._existing(self.folder(me.run_id) / MODEL_DIR / HEAD)

    @staticmethod
    def _existing(path: Path) -> Path:
        if not path.is_file():
            raise ProblemError(404, "no-such-file", "this run has no such file")
        return path

    def incoming(self, me: NodeIdentity) -> Path:
        """Where the body of an upload is written until it has been checked."""
        folder = self.folder(me.run_id) / INCOMING_DIR
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{uuid.uuid4().hex}.safetensors"

    def refuse_early(self, me: NodeIdentity, round_id: str) -> None:
        """Before the body is read: is this round open, and has this node not sent yet?"""
        with self.db.session() as s:
            run = self._run(s, me.run_id)
            self._check_open(run.status, run.current_round, round_id)
            view = self._chain(s, run)
            if view is not None and (view.round is None or view.round.chain_round_id is None):
                raise ProblemError(
                    409, "round-not-on-chain", f"{round_id} is not open on the chain yet"
                )
            if view is not None and not s.scalar(
                select(LiveNode.address).where(
                    LiveNode.run_id == me.run_id, LiveNode.node_id == me.node_id
                )
            ):
                raise ProblemError(409, "no-wallet", "this node has not proven a wallet yet")
            if me.node_id in self._sent(s, run):
                raise _already(round_id)

    @staticmethod
    def _check_open(status: str, current: int, round_id: str) -> None:
        if status != "open" or round_name(current) != round_id:
            raise ProblemError(409, "round-not-open", f"{round_id} is not open for updates")

    def receive(
        self, me: NodeIdentity, round_id: str, body: Path, sha256: str, seconds: float | None
    ) -> lm.NodeReceipt:
        """Check an uploaded file and give it its place in the round. ``body`` is moved, or left
        for the caller to delete."""
        try:
            meta = read_metadata(body)
        except (ArtifactError, ValueError, OSError):
            raise ProblemError(
                422, "not-an-update", "the file is not a DeLoRA-Shield safetensors update"
            ) from None
        size = body.stat().st_size
        with self.db.session() as s:
            run = self._run(s, me.run_id)
            r, model = run.current_round, run.model
            self._check_open(run.status, r, round_id)
        lora = json.loads((self.folder(me.run_id) / MODEL_DIR / TASK).read_text())["lora"]
        if meta.client_id != me.node_id:
            raise ProblemError(
                403, "wrong-node", "the update names another node than the one this key belongs to"
            )
        wrong = [
            what
            for what, is_, must in (
                ("kind", meta.kind, "update_delta"),
                ("round", meta.round_id, round_id),
                ("model", meta.model_spec, model),
                ("LoRA rank", meta.lora_r, int(lora["r"])),
                ("LoRA alpha", float(meta.lora_alpha), float(lora["alpha"])),
            )
            if is_ != must
        ]
        if wrong:
            raise ProblemError(
                422, "wrong-update", f"the update is for another {' and '.join(wrong)}"
            )
        if meta.n_samples > MAX_SAMPLES:
            raise ProblemError(
                422, "wrong-update", f"an update stands for at most {MAX_SAMPLES} training examples"
            )
        now = utcnow()
        try:
            with self.db.session() as s:
                if not self._hold_open(s, me.run_id, r):
                    raise ProblemError(409, "round-not-open", f"{round_id} is not open for updates")
                s.add(
                    LiveUpdate(
                        run_id=me.run_id,
                        round_index=r,
                        node_id=me.node_id,
                        sha256=sha256,
                        size_bytes=size,
                        n_samples=meta.n_samples,
                        seconds=seconds,
                        received_utc=now,
                    )
                )
                s.flush()  # a second update of this node stops here
                target = self._update_file(me.run_id, r, me.node_id)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(body, target)
        except IntegrityError:
            raise _already(round_id) from None
        log.info(
            "live update received",
            extra={"run_id": me.run_id, "client_id": me.node_id, "round": round_id},
        )
        self._write_progress(me.run_id)
        self._close_if_complete(me.run_id)
        return lm.NodeReceipt(
            run_id=me.run_id,
            round_id=round_id,
            node_id=me.node_id,
            sha256=sha256,
            received_utc=iso(now) or "",
        )

    def _write_progress(self, run_id: str) -> None:
        """What every page shows of a round under way: who has sent, and how many take part."""
        with self.db.session() as s:
            run = self._run(s, run_id)
            if run.status != "open":
                return
            rdir = self.folder(run_id) / round_name(run.current_round)
            nodes = {
                u.node_id: {"sha256": u.sha256, "n_samples": u.n_samples, "seconds": u.seconds}
                for u in self._sent(s, run).values()
            }
            active = s.scalar(
                select(func.count())
                .select_from(LiveNode)
                .where(LiveNode.run_id == run_id, LiveNode.revoked_utc.is_(None))
            )
            if rdir.is_dir():
                write_json(rdir / PROGRESS, {"nodes": nodes, "expected": int(active or 0)})


def _already(round_id: str) -> ProblemError:
    return ProblemError(
        409, "already-sent", f"this node has already sent its update for {round_id}"
    )
