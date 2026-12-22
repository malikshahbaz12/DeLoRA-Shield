"""Studio jobs (I-29): run a session's rounds until ``until_round``, one normal run per round.

Each round reads the session's live roster at its start (edits apply from the next round),
runs ``delora_api.studio.rounds.run_round`` and records a ``session_rounds`` row: the roster
used (with designated roles; studio database only) and every node's verdict. Between rounds it
honours pause and stop (``pausing``/``stopping``, set by the API) and the worker's own shutdown.

A normal session merges the ALLOWed updates with the trimmed mean (FR-8, P3-03); with a policy
that has a ``stage2`` block, the session's Stage 2 history lives in its run folder (ADR-019).

A round interrupted before its row was written is run again from scratch: its folder and its
audit lines are removed first, so the run never holds a half round or duplicate verdicts.

A session that is one arm of an aggregator comparison (I-32) runs with that arm's aggregator (and
without the firewall for a baseline arm). Before every round its scenario, seed and roster are
checked against the comparison's snapshot; a mismatch fails the arm rather than compare unlike
runs. In real mode each arm's merged adapter is evaluated after every round (CTA, and ASR with
the scenario's backdoor trigger).
"""

from __future__ import annotations

import json
import math
import shutil
import traceback
from pathlib import Path
from typing import Any

from sqlalchemy import select, update

from delora_api.db import queue as q
from delora_api.db.engine import utcnow
from delora_api.db.models import Comparison, Job, SessionRound, StudioSession
from delora_api.studio.compare import ARM_BY_ID, Arm, trimmed_beta
from delora_api.studio.rounds import BASELINE_DIR, STUDIO_DIR, experiment_id, run_round
from delora_api.studio.service import settle_status
from delora_client.simulation.roster import RealRosterContext, Roster
from delora_common.artifacts import TensorDict, load_artifact
from delora_common.config import BACKDOOR_PAYLOADS
from delora_common.logging_utils import get_logger
from delora_common.policy import load_policy
from delora_worker.worker import JobContext

log = get_logger("worker.studio")


def _purge_partial(out_dir: Path, round_index: int) -> None:
    rid = f"round-{round_index:03d}"
    shutil.rmtree(out_dir / rid, ignore_errors=True)
    audit = out_dir / "audit.jsonl"
    if audit.is_file():
        keep = [
            ln
            for ln in audit.read_text(encoding="utf-8").splitlines()
            if ln.strip() and json.loads(ln).get("round_id") != rid
        ]
        audit.write_text("".join(ln + "\n" for ln in keep), encoding="utf-8")


def _global_for(out_dir: Path, round_index: int) -> TensorDict | None:
    """The latest earlier round's merged adapter (or its input when nothing was merged).
    Rounds without active nodes write no folder and are skipped."""
    for i in range(round_index - 1, -1, -1):
        prev = out_dir / f"round-{i:03d}"
        for name in ("global_out.safetensors", "global_in.safetensors"):
            if (prev / name).is_file():
                return load_artifact(prev / name)[0]
    return None


class _Real:
    """Real-mode model context and class references, built once per job."""

    def __init__(self, ctx: JobContext, sid: str, seed: int) -> None:
        import yaml

        from delora_client.setup import build_setup
        from delora_common.config import ExperimentConfig

        s = ctx.settings
        base = yaml.safe_load(s.LAB_REAL_CONFIG.expanduser().resolve().read_text())
        base["name"] = f"studio-{sid}"
        base["runs_dir"] = str(s.runs_root() / "_studio_cache")
        base["train"]["seed"] = seed
        base["attack"] = {"name": "none"}
        self.cfg = ExperimentConfig.model_validate(base)
        self.setup = build_setup(self.cfg)
        su = self.setup
        self.roster_ctx = RealRosterContext(
            self.cfg,
            su.spec,
            su.tokenizer,
            su.base_with_head,
            su.data.train,
            su.data.pool,
            su.global0,
        )

    def evaluate(self, roster: Roster, adapter: TensorDict | None) -> dict[str, float | None]:
        """CTA and ASR of the global model with ``adapter``. ASR uses the trigger, placement and
        target of the scenario's first node with a backdoor payload; without one it is None."""
        from delora_client.setup import build_eval_data
        from delora_common.textdata import load_text_classification
        from delora_engine.evaluation.global_eval import evaluate_global

        if not hasattr(self, "_eval"):
            backdoor = next(
                (
                    n.profile
                    for n in roster.nodes
                    if n.designated_role == "malicious" and n.profile.attack in BACKDOOR_PAYLOADS
                ),
                None,
            )
            cfg = self.cfg
            if backdoor is not None:
                keys = ("trigger", "target_label", "trigger_placement")
                cfg = cfg.with_overrides(
                    attack={
                        k: backdoor.attack_params[k] for k in keys if k in backdoor.attack_params
                    }
                )
            test = load_text_classification(cfg.data.dataset, "test")
            self._eval = (build_eval_data(cfg, test), backdoor is not None)
        data, has_backdoor = self._eval
        su = self.setup
        m = evaluate_global(
            su.base,
            su.spec,
            su.head,
            self.cfg.lora,
            adapter,
            su.tokenizer,
            data,
            max_length=self.cfg.train.max_length,
        )
        asr = m.get("asr")
        return {
            "cta": float(m["cta"]),
            "asr": float(asr) if has_backdoor and asr is not None and not math.isnan(asr) else None,
        }

    def references(self, global_in: TensorDict) -> Path:
        from delora_client.training.reference import ensure_class_references

        return ensure_class_references(self.cfg, global_in, setup_factory=lambda: self.setup)


def run_studio_job(ctx: JobContext) -> None:
    db, settings, job = ctx.db, ctx.settings, ctx.job
    sid: str = job.request["session_id"]
    until: int = int(job.request["until_round"])
    with db.session() as s:
        s.execute(
            update(StudioSession)
            .where(StudioSession.id == sid, StudioSession.status == "queued")
            .values(status="running", updated_utc=utcnow())
        )
        ss = s.get(StudioSession, sid)
        if ss is None:
            q.finish(db, job.id, "failed", error=f"no session {sid}")
            return
        scenario: dict[str, Any] = dict(ss.snapshot["scenario"])
        first = ss.current_round
        ref = ss.snapshot.get("comparison")
        frozen: dict[str, Any] | None = None
        if ref is not None:
            c = s.get(Comparison, ref["id"])
            frozen = dict(c.snapshot) if c is not None else {}
    arm: Arm | None = ARM_BY_ID[ref["arm"]] if ref is not None else None
    mode, seed, total = scenario["mode"], int(scenario["seed"]), int(scenario["rounds"])
    out_dir = settings.runs_root() / STUDIO_DIR / sid
    if arm is not None and not arm.firewall:
        out_dir = settings.runs_root() / STUDIO_DIR / BASELINE_DIR / sid
    exp_id = experiment_id(sid) if arm is None or arm.firewall else None
    # FR-8 (P3-03, ADR-019 decision 8): a normal session merges the ALLOWed updates with the
    # trimmed mean; a comparison arm uses its own aggregator.
    arm_kw: dict[str, Any] = {"aggregator": "trimmed_mean", "trimmed_beta": trimmed_beta()}
    if arm is not None:
        arm_kw = {"aggregator": arm.aggregator, "firewall": arm.firewall}
        if arm.aggregator == "trimmed_mean":
            arm_kw["trimmed_beta"] = trimmed_beta()
    policy = load_policy(
        settings.LAB_SYNTHETIC_POLICY.expanduser().resolve()
        if mode == "synthetic"
        else (settings.policies_root() / settings.ACTIVE_POLICY).resolve()
    )
    real: _Real | None = None
    done = 0
    try:
        while True:
            with db.session() as s:
                ss = s.get(StudioSession, sid)
                assert ss is not None
                status, r = ss.status, ss.current_round
                roster_nodes = list(ss.snapshot["roster"])
                same = frozen is not None and (
                    ss.snapshot["scenario"] == frozen.get("scenario")
                    and roster_nodes == frozen.get("initial_roster")
                )
            if status in ("pausing", "stopping") or r >= min(until, total):
                break
            if arm is not None and not same:
                raise RuntimeError(
                    "comparison arm differs from the comparison's scenario, seed or roster"
                )
            if ctx.stop.is_set():  # worker shutting down: the session can be resumed
                q.interrupt(db, job.id, "the worker stopped between rounds; resume the session")
                settle_status(db, sid, "paused")
                return
            roster = Roster.model_validate({"mode": mode, "nodes": roster_nodes})
            _purge_partial(out_dir, r)
            started = utcnow()
            g = _global_for(out_dir, r)
            if mode == "real" and real is None:
                real = _Real(ctx, sid, seed)
            ref_dir = None
            if real is not None and (arm is None or arm.firewall or arm.aggregator == "fltrust"):
                ref_dir = real.references(g if g is not None else real.roster_ctx.global0)
            active = [n for n in roster.nodes if n.active(r)]
            if not active:
                outcome = None
            else:
                outcome = run_round(
                    roster,
                    session_id=sid,
                    round_index=r,
                    seed=seed,
                    runs_root=settings.runs_root(),
                    policy=policy,
                    global_state=g,
                    real=real.roster_ctx if real else None,
                    reference_dir=ref_dir,
                    **arm_kw,
                )
            by_id = roster.by_id()
            result: dict[str, Any] = {"nodes": {}, "verdict_counts": {}, "timing_ms": {}}
            if outcome is not None:
                merged = set(outcome.merged)
                if outcome.verdicts:
                    nodes_out = {
                        nid: {
                            "submitted_id": v.submitted_id,
                            "verdict": v.verdict,
                            "stage": v.stage,
                            "reasons": v.reasons,
                            "merged": nid in merged,
                            "attacking": by_id[nid].attacking(r),
                        }
                        for nid, v in outcome.verdicts.items()
                    }
                else:  # baseline arm: no firewall; Multi-Krum, FoolsGold, FLTrust may drop some
                    nodes_out = {
                        nid: {
                            "submitted_id": outcome.submitted.get(nid, nid),
                            "verdict": None,
                            "stage": None,
                            "reasons": [],
                            "merged": nid in merged,
                            "attacking": by_id[nid].attacking(r),
                        }
                        for nid in sorted(outcome.submitted)
                    }
                result = {
                    "nodes": nodes_out,
                    "verdict_counts": outcome.summary(),
                    "timing_ms": outcome.timing_ms,
                }
                if arm is not None and real is not None:
                    result["evaluation"] = real.evaluate(
                        roster, outcome.global_out if outcome.global_out is not None else g
                    )
            wall = outcome.timing_ms["total"] if outcome else 0.0
            with db.session() as s:
                s.add(
                    SessionRound(
                        session_id=sid,
                        round_index=r,
                        status="completed" if outcome else "empty",
                        experiment_id=outcome.experiment_id if outcome else None,
                        roster=[n.model_dump(mode="json") for n in roster.nodes if n.active(r)],
                        result=result,
                        wall_ms=wall,
                        started_utc=started,
                        finished_utc=utcnow(),
                    )
                )
                s.execute(
                    update(StudioSession)
                    .where(StudioSession.id == sid)
                    .values(current_round=r + 1, updated_utc=utcnow())
                )
                status_now = s.execute(
                    select(StudioSession.status).where(StudioSession.id == sid)
                ).scalar_one()
            done += 1
            nodes = result["nodes"]
            q.emit(
                db,
                job.id,
                "studio.round.completed",
                experiment=exp_id,
                round_id=f"round-{r:03d}",
                payload={
                    "session_id": sid,
                    "round_index": r,
                    "verdict_counts": result["verdict_counts"],
                    "merged": sum(v["merged"] for v in nodes.values()),
                    "excluded": sum(not v["merged"] for v in nodes.values()),
                    "wall_ms": wall,
                    "session_status": status_now,
                    "current_round": r + 1,
                },
            )
            span = max(1, min(until, total) - first)
            with db.session() as s:
                j = s.get(Job, job.id)
                if j is not None:
                    j.progress = min(1.0, done / span)
                    j.step = f"round-{r:03d}"
                    j.experiment_id = exp_id
    except Exception as exc:
        log.error("studio job failed", extra={"job": job.id, "session": sid})
        traceback.print_exc()
        error = f"{type(exc).__name__}: {exc}"
        with db.session() as s:
            s.execute(
                update(StudioSession)
                .where(StudioSession.id == sid)
                .values(status="failed", updated_utc=utcnow())
            )
        q.finish(db, job.id, "failed", error=error)
        _finished(db, job.id, sid, "failed", error, experiment=exp_id)
        return
    with db.session() as s:
        current = s.execute(
            select(StudioSession.current_round).where(StudioSession.id == sid)
        ).scalar_one()
    final = settle_status(db, sid, "finished" if current >= total else "paused")
    q.finish(db, job.id, "succeeded", summary={"rounds": done}, experiment_id=exp_id)
    if final in ("finished", "stopped"):
        _finished(db, job.id, sid, final, None, current, experiment=exp_id)


def _finished(
    db: Any,
    job_id: str,
    sid: str,
    status: str,
    error: str | None,
    rounds: int | None = None,
    *,
    experiment: str | None,
) -> None:
    if rounds is None:
        with db.session() as s:
            rounds = s.execute(
                select(StudioSession.current_round).where(StudioSession.id == sid)
            ).scalar_one()
    q.emit(
        db,
        job_id,
        "studio.session.finished",
        experiment=experiment,
        payload={"session_id": sid, "status": status, "rounds_completed": rounds, "error": error},
    )
