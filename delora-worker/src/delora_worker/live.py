"""Live jobs (ADR-023): prepare a run's model, and judge a round whose updates came over the network.

``prepare`` builds what every node needs: the frozen head, the first adapter and the training
settings. ``judge`` writes the round's manifest from what arrived, runs the unchanged firewall,
merges the allowed updates with the trimmed mean (FR-8), measures the new model on the
coordinator's own test data and opens the next round with it.

The files are those of every other run, so the console needs no second way to read them. A step
that was interrupted is simply done again: it starts from the updates that arrived.
"""

from __future__ import annotations

import json
import math
import shutil
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from sqlalchemy import case, func, select, update

from delora_api.db import queue as q
from delora_api.db.engine import utcnow
from delora_api.db.models import LiveNode, LiveRun, LiveUpdate
from delora_api.live import wallets
from delora_api.live.service import (
    HEAD,
    LIVE_DIR,
    MODEL_DIR,
    PROGRESS,
    STARTED_FROM,
    TASK,
    experiment_id,
    policy_path,
    round_name,
    write_json,
)
from delora_api.measured import STATE_FILE
from delora_api.service import MERGE_RECORD
from delora_api.settings import Settings
from delora_api.studio.compare import trimmed_beta
from delora_api.studio.rounds import STAGE2_DIR
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.config import ExperimentConfig
from delora_common.hashing import sha256_file
from delora_common.logging_utils import get_logger
from delora_common.manifest import environment
from delora_common.policy import load_policy
from delora_common.sources import model_source
from delora_worker.worker import JobContext

log = get_logger("worker.live")
MADE = "global_out.safetensors"
AUDIT = "audit.jsonl"
#: heads and class references, shared by all live runs with the same settings
CACHE_DIR = "_live_cache"


#: With fewer, no value can be cut from each end and still leave one.
MIN_MERGE = 3


def trim_for(n: int) -> float:
    """The trimmed mean's beta for ``n`` updates: the project's, but at least one update from each
    end. A fifth of four is less than one, so nothing was cut and one huge update was the model."""
    beta = trimmed_beta()
    return beta if math.floor(beta * n) >= 1 else 1.5 / n if n > MIN_MERGE else 1 / 3


class _Stopped(Exception):  # noqa: N818 - not an error: the worker is shutting down
    pass


@dataclass(frozen=True)
class _Run:
    id: str
    model: str
    rounds: int
    current_round: int
    policy_file: str
    folder: Path


class _Coordinator:
    """The run's model as the server holds it: it makes the frozen head and the class references
    from the coordinator's own data, and measures each new model. It never sees a node's data."""

    def __init__(self, settings: Settings, model: str) -> None:
        from delora_client.setup import build_setup

        path = settings.LIVE_CONFIG_DIR.expanduser().resolve() / f"{model}.yaml"
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        raw["runs_dir"] = str(settings.runs_root() / CACHE_DIR)
        self.cfg = ExperimentConfig.model_validate(raw)
        self.setup = build_setup(self.cfg)

    def references(self, start: TensorDict) -> Path:
        from delora_client.training.reference import ensure_class_references

        return ensure_class_references(self.cfg, start, setup_factory=lambda: self.setup)

    def accuracy(self, adapter: TensorDict) -> dict[str, float | None]:
        """Clean test accuracy. There is no attack success rate: nobody knows what a real attacker
        would have planted."""
        from delora_engine.evaluation.global_eval import evaluate_global

        su = self.setup
        m = evaluate_global(
            su.base,
            su.spec,
            su.head,
            self.cfg.lora,
            adapter,
            su.tokenizer,
            su.eval_data,
            max_length=self.cfg.train.max_length,
        )
        return {"cta": float(m["cta"]), "asr": None}

    def save(self, path: Path, tensors: TensorDict, round_id: str) -> Path:
        meta = build_metadata(
            tensors,
            client_id="coordinator",
            round_id=round_id,
            model_spec=self.cfg.model,
            lora_r=self.cfg.lora.r,
            lora_alpha=self.cfg.lora.alpha,
            kind="global_adapter",
        )
        return save_artifact(path, tensors, meta)


def run_live_job(ctx: JobContext) -> None:
    db, jid = ctx.db, ctx.job.id
    run_id, action = str(ctx.job.request["run_id"]), str(ctx.job.request["action"])
    try:
        with db.session() as s:
            row = s.get(LiveRun, run_id)
            if row is None:
                q.finish(db, jid, "failed", error=f"no live run {run_id}")
                return
            run = _Run(
                row.id,
                row.model,
                row.rounds,
                row.current_round,
                row.policy_file,
                ctx.settings.runs_root() / LIVE_DIR / row.id,
            )
        if action == "prepare":
            _prepare(ctx, run)
        else:
            _judge(ctx, run)
    except _Stopped:
        q.interrupt(db, jid, "the worker stopped during this step; start it again")
    except Exception as exc:
        log.error("live job failed", extra={"job": jid, "run_id": run_id})
        traceback.print_exc()
        error = f"{type(exc).__name__}: {exc}"
        q.finish(db, jid, "failed", error=error)
        with db.session() as s:
            # A round that could not be judged keeps its updates and can be judged again.
            s.execute(
                update(LiveRun)
                .where(LiveRun.id == run_id, LiveRun.status.in_(("preparing", "judging")))
                .values(
                    status="failed" if action == "prepare" else "open",
                    error=error,
                    updated_utc=utcnow(),
                )
            )


def _go_on(ctx: JobContext) -> None:
    if ctx.stop.is_set():
        raise _Stopped


def _expected(ctx: JobContext, run: _Run) -> int:
    with ctx.db.session() as s:
        n = s.scalar(
            select(func.count())
            .select_from(LiveNode)
            .where(LiveNode.run_id == run.id, LiveNode.revoked_utc.is_(None))
        )
    return int(n or 0)


def _lay_out(ctx: JobContext, run: _Run, c: _Coordinator, r: int, start: TensorDict) -> None:
    """The folder of a round that is about to open."""
    rdir = run.folder / round_name(r)
    (rdir / "updates").mkdir(parents=True, exist_ok=True)
    c.save(rdir / STARTED_FROM, start, rdir.name)
    write_json(rdir / PROGRESS, {"nodes": {}, "expected": _expected(ctx, run)})


def _advance(ctx: JobContext, run: _Run, to: int, summary: dict[str, Any]) -> None:
    """End the job, then open round ``to``. In this order: an open round can be closed at once, and
    then the run's one job slot has to be free."""
    q.finish(ctx.db, ctx.job.id, "succeeded", summary=summary, experiment_id=experiment_id(run.id))
    with ctx.db.session() as s:
        s.execute(
            update(LiveRun)
            .where(LiveRun.id == run.id)
            .values(
                current_round=to,
                status=case(
                    (LiveRun.status == "stopped", "stopped"),
                    else_="finished" if to >= run.rounds else "open",
                ),
                error=None,
                updated_utc=utcnow(),
            )
        )


def _status(ctx: JobContext, run: _Run) -> str:
    with ctx.db.session() as s:
        return str(s.execute(select(LiveRun.status).where(LiveRun.id == run.id)).scalar_one())


def _prepare(ctx: JobContext, run: _Run) -> None:
    from delora_common.textdata import label_words

    c = _Coordinator(ctx.settings, run.model)
    _go_on(ctx)
    su, cfg = c.setup, c.cfg
    shared = run.folder / MODEL_DIR
    shared.mkdir(parents=True, exist_ok=True)
    if su.globals.head_path is not None:
        shutil.copyfile(su.globals.head_path, shared / HEAD)
    write_json(
        shared / TASK,
        {
            "model": model_source(cfg.model),
            "labels": list(label_words(cfg.data.dataset)),
            "lora": cfg.lora.model_dump(mode="json"),
            "train": cfg.train.model_dump(mode="json", exclude={"seed", "device", "num_threads"}),
        },
    )
    write_json(run.folder / STATE_FILE, {"initial": c.accuracy(su.global0), "rounds": []})
    _go_on(ctx)
    if _status(ctx, run) != "stopped":
        _lay_out(ctx, run, c, 0, su.global0)
    _advance(ctx, run, 0, {"action": "prepare"})


def _start_over(run: _Run, rdir: Path, arrived: set[str]) -> None:
    """Leave only what the nodes sent and what they started from."""
    keep = {"updates", STARTED_FROM, PROGRESS}
    for p in rdir.iterdir():
        if p.name not in keep:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in (rdir / "updates").iterdir():
        if p.suffix != ".safetensors" or p.stem not in arrived:
            p.unlink()
    audit = run.folder / AUDIT
    if audit.is_file():
        lines = audit.read_text(encoding="utf-8").splitlines()
        kept = [ln for ln in lines if ln.strip() and json.loads(ln).get("round_id") != rdir.name]
        audit.write_text("".join(ln + "\n" for ln in kept), encoding="utf-8")


def _judge(ctx: JobContext, run: _Run) -> None:
    from delora_engine.aggregation import get_aggregator
    from delora_engine.firewall import pipeline

    r = run.current_round
    rdir = run.folder / round_name(r)
    with ctx.db.session() as s:
        rows = s.scalars(
            select(LiveUpdate).where(LiveUpdate.run_id == run.id, LiveUpdate.round_index == r)
        )
        arrived = {u.node_id: (u.sha256, u.seconds) for u in rows}
        row = s.get(LiveRun, run.id)
        assert row is not None
        # ADR-025: with wallets of their own, only what was revealed on the chain is judged
        left_out = wallets.left_out(s, row, experiment_id(run.id), rdir.name)
        own_wallets = row.own_wallets
    arrived = {n: v for n, v in arrived.items() if n not in left_out}
    if not arrived:
        raise ValueError("no update was revealed on the chain, so there is nothing to judge")
    _start_over(run, rdir, set(arrived))
    policy = load_policy(policy_path(ctx.settings, run.policy_file))
    c = _Coordinator(ctx.settings, run.model)
    cfg = c.cfg
    if policy.model != cfg.model:
        raise ValueError(f"policy {policy.version} is for {policy.model}, the run for {cfg.model}")
    (rdir / "manifest.json").write_text(
        json.dumps(
            {
                "kind": "round",
                "round_id": rdir.name,
                "experiment": LIVE_DIR,
                "live": True,
                "live_run": run.id,
                "mode": "real",
                "simulated": False,
                "federated": True,
                **({"own_wallets": True, "left_out": left_out} if own_wallets else {}),
                "client_ids": sorted(arrived),
                "declared_sha256": {n: sha for n, (sha, _) in sorted(arrived.items())},
                "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "model_spec": cfg.model,
                # what the nodes trained on is theirs to know; the coordinator's data is not it
                "config": cfg.model_dump(
                    mode="json", exclude={"attack", "sweep", "name", "data", "runs_dir"}
                ),
                "sources": {"model": model_source(cfg.model), "dataset": None},
                "timing_s": {f"client:{n}": t for n, (_, t) in arrived.items() if t is not None},
                "environment": environment(),
            },
            indent=1,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    start, _ = load_artifact(rdir / STARTED_FROM)
    _go_on(ctx)
    refs = c.references(start) if policy.stage1.needs_references else None
    if refs is not None and own_wallets:
        # validators judge the round again and need the same references (ADR-026)
        refs = Path(shutil.copytree(refs, rdir / "reference", dirs_exist_ok=True))
    _go_on(ctx)
    result = pipeline.run(
        rdir,
        policy,
        audit_log=run.folder / AUDIT,
        reference_dir=refs,
        primary=True,
        stage2_root=run.folder / STAGE2_DIR if policy.stage2 is not None else None,
    )
    allowed = sorted(result.allowed())
    method = "nothing merged: no update was allowed"
    if policy.stage1.enabled and result.stage1 is None:
        # Files that Stage 0 refused left too few to compare. The others passed a check of their
        # format only: one broken file must not switch the firewall off for everybody.
        allowed, method = [], "nothing merged: too few valid updates to compare with each other"
    elif 0 < len(allowed) < MIN_MERGE:
        allowed, method = [], f"nothing merged: a robust merge needs {MIN_MERGE} allowed updates"
    made, norm = start, 0.0
    if allowed:
        beta = trim_for(len(allowed))
        method = f"trimmed_mean (engine aggregator, beta {beta:.3g})"
        ups = [load_artifact(rdir / "updates" / f"{n}.safetensors")[0] for n in allowed]
        mean = get_aggregator("trimmed_mean", beta=beta)(ups, None)
        norm = float(sum(float((v.astype(np.float64) ** 2).sum()) for v in mean.values()) ** 0.5)
        made = {k: (start[k] + mean[k]).astype(np.float32) for k in start}
        c.save(rdir / MADE, made, rdir.name)
    write_json(
        rdir / MERGE_RECORD,
        {
            "method": method,
            "included": allowed,
            "excluded": sorted(set(arrived) - set(allowed)),
            "norm": norm,
            "saved": True,
        },
    )
    _go_on(ctx)
    state_path = run.folder / STATE_FILE
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["rounds"] = [row for row in state["rounds"] if row["round"] != r] + [
        {
            "round": r,
            "global_out_sha256": sha256_file(rdir / MADE) if allowed else None,
            "allowed": allowed,
            "row": {"round": r, "round_id": rdir.name, "merged": len(allowed), **c.accuracy(made)},
        }
    ]
    write_json(state_path, state)
    if r + 1 < run.rounds and _status(ctx, run) != "stopped":
        _lay_out(ctx, run, c, r + 1, made)
    _advance(ctx, run, r + 1, {"action": "judge", "round": rdir.name, "merged": len(allowed)})
