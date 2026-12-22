"""Detection Lab worker process: ``python -m delora_api.lab.worker <job_dir>``.

The job worker (``delora_worker``, I-27) starts this process for each claimed lab job; the
``jobs.slot`` column keeps it to one lab job at a time across all workers. The process reads
``<job_dir>/job.json``, writes its output to ``out_dir`` (``runs/lab/<job id>``) and reports by
appending JSON lines to ``<job_dir>/progress.jsonl``::

    {"progress": 0.4, "step": "stage1", "message": "...", "event": {"type": ..., "round": ...}}

Steps per round: simulate -> stage0 -> stage1 -> aggregate. ``progress`` is the share of the whole
run that is done, and never falls. In real mode the simulator trains every round before the
firewall judges the first one, so training is the first half and the firewall's part of the rounds
shares the second.

* ``synthetic``: rows from the engine's synthetic generator (DR-002 testbed), written as a
  round folder, then ONLY the firewall (policy ``experiments/lab/synthetic_policy.yaml``).
* ``real``: the EXISTING simulator (``build_setup``/``SimContext``/``simulate_rounds``, the
  same calls ``python -m delora_client.simulate`` makes) with a config generated from
  ``experiments/configs/demo_40.yaml``; then coordinator class references and the firewall
  with the active policy. Together with ``delora_api.capabilities`` (the attack registry), this is
  where the API package imports delora_client.

Every round manifest carries ``lab: true``, ``mode`` and ``simulated: true``. The aggregate step
averages the ALLOWed updates (FedAvg, engine aggregator) and records who was included.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

from delora_api.lab.models import LabJobRequest
from delora_common.artifacts import load_artifact
from delora_common.manifest import environment
from delora_common.policy import FirewallPolicy, load_policy
from delora_engine.aggregation import aggregate
from delora_engine.firewall import pipeline

#: How often real mode looks for newly trained client updates.
WATCH_S = 2.0


class Reporter:
    def __init__(self, job_dir: Path, rounds: int) -> None:
        self.path = job_dir / "progress.jsonl"
        self.rounds = rounds
        #: Set once every round is trained: from then on a round's steps (0.5..1) fill the second
        #: half of the run instead of the second half of their own round.
        self.trained = False
        self._updates = -1

    def emit(
        self,
        r: int,
        step: str,
        within: float,
        message: str,
        event: dict[str, Any] | None = None,
    ) -> None:
        """``within``: progress inside round ``r`` (0..1)."""
        done = (r + within) / self.rounds
        if self.trained:
            done = 0.5 + 0.5 * (r + 2 * within - 1) / self.rounds
        self._write(done, step, message, event)

    def training(self, n: int, total: int) -> None:
        """Real mode: ``n`` of the client updates of all rounds are trained. A smaller count than
        before means that a resume file was read while the simulator wrote it."""
        if n <= self._updates:
            return
        self._updates = n
        self._write(0.5 * n / total, "simulate", f"trained {n}/{total} client updates", None)

    def _write(self, done: float, step: str, message: str, event: dict[str, Any] | None) -> None:
        line = {
            "progress": round(min(1.0, done), 4),
            "step": step,
            "message": message,
            "event": event,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
        print(message, flush=True)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _patch_manifest(rdir: Path, extra: dict[str, Any]) -> None:
    p = rdir / "manifest.json"
    m = json.loads(p.read_text())
    m.update(extra)
    p.write_text(json.dumps(m, indent=1, sort_keys=True))


def _firewall(
    rep: Reporter,
    r: int,
    rdir: Path,
    policy: FirewallPolicy,
    reference_dir: Path | None = None,
) -> dict[str, int]:
    rid = rdir.name
    rep.emit(r, "stage0", 0.55, f"{rid}: Stage 0 validation")
    res = pipeline.run(rdir, policy, reference_dir=reference_dir, primary=True)
    for rec in res.records:
        rep.emit(
            r,
            "stage0",
            0.6,
            f"{rid}: {rec.client_id} {'rejected' if rec.stage == 'stage0' else 'validated'}",
            {
                "type": "client.validated",
                "round": rid,
                "payload": {"client_id": rec.client_id, "passed": rec.stage != "stage0"},
            },
        )
    s1 = res.stage1
    rep.emit(
        r,
        "stage1",
        0.75,
        f"{rid}: Stage 1 {'ran' if s1 else 'skipped'}"
        + (f" in {s1.seconds * 1000:.0f} ms, ratio {s1.spectral_ratio:.3f}" if s1 else ""),
        {
            "type": "stage1.completed",
            "round": rid,
            "payload": {
                "ran": s1 is not None,
                "spectral_ratio": s1.spectral_ratio if s1 else None,
                "triggered": s1.triggered if s1 else None,
                "stage1_ms": s1.seconds * 1000 if s1 else None,
            },
        },
    )
    counts: dict[str, int] = {}
    for rec in res.records:
        counts[rec.verdict.value] = counts.get(rec.verdict.value, 0) + 1
        rep.emit(
            r,
            "stage1",
            0.8,
            f"{rid}: {rec.client_id} {rec.verdict.value}",
            {
                "type": "verdict.issued",
                "round": rid,
                "payload": {
                    "client_id": rec.client_id,
                    "verdict": rec.verdict.value,
                    "stage": rec.stage,
                    "reasons": rec.reasons,
                },
            },
        )
    allowed = set(res.allowed())
    rep.emit(r, "aggregate", 0.9, f"{rid}: FedAvg over {len(allowed)} allowed updates")
    ups = [load_artifact(rdir / "updates" / f"{c}.safetensors")[0] for c in sorted(allowed)]
    agg: dict[str, Any] = {
        "method": "fedavg (engine aggregator, equal weights)",
        "included": sorted(allowed),
        "excluded": sorted({r.client_id for r in res.records} - allowed),
    }
    if ups:
        g = aggregate("fedavg", ups)
        agg["norm"] = float(sum(float((v.astype("float64") ** 2).sum()) for v in g.values()) ** 0.5)
    (rdir / "lab_aggregate.json").write_text(json.dumps(agg, indent=1))
    rep.emit(
        r,
        "aggregate",
        1.0,
        f"{rid}: done {counts}",
        {"type": "round.completed", "round": rid, "payload": {"verdict_counts": counts}},
    )
    return counts


def run_synthetic(job: dict[str, Any], req: LabJobRequest, rep: Reporter) -> dict[str, int]:
    from delora_api.lab import scenario
    from delora_engine.evaluation.synthetic import write_round

    out = Path(job["out_dir"])
    policy = load_policy(job["synthetic_policy"])
    total: dict[str, int] = {}
    for r in range(req.rounds):
        rid = f"round-{r:03d}"
        rep.emit(
            r,
            "simulate",
            0.0,
            f"{rid}: generating {req.n_clients} synthetic clients",
            {"type": "round.started", "round": rid, "payload": {"n_clients": req.n_clients}},
        )
        rows, bad = scenario.rows(req.n_clients, req.attacker_ratio, req.attack, req.seed, r)
        rdir = write_round(out, rows, round_id=rid)
        ids = [f"client-{i:02d}" for i in range(req.n_clients)]
        _patch_manifest(
            rdir,
            {
                "kind": "round",
                "experiment": "lab",
                "round_id": rid,
                "client_ids": ids,
                "created_utc": _now(),
                "environment": environment(),
                "lab": True,
                "mode": "synthetic",
                "simulated": True,
                "lab_request": req.model_dump(),
                "generator": "delora_engine.evaluation.synthetic (DR-002) via delora_api.lab.scenario",
            },
        )
        labels = out / "_labels"
        labels.mkdir(exist_ok=True)
        doc = {
            "round_id": rid,
            "labels": {c: (req.attack if i in bad else "honest") for i, c in enumerate(ids)},
        }
        (labels / f"{rid}.json").write_text(json.dumps(doc, indent=1))
        for v, n in _firewall(rep, r, rdir, policy).items():
            total[v] = total.get(v, 0) + n
    return total


def _real_config(job: dict[str, Any], req: LabJobRequest) -> Any:
    import yaml

    from delora_common.config import ExperimentConfig

    base = yaml.safe_load(Path(job["real_base_config"]).read_text())
    base["name"] = job["id"]
    base["runs_dir"] = str(Path(job["out_dir"]).parent)
    base["data"].update(n_clients=req.n_clients, dirichlet_alpha=req.dirichlet_alpha, seed=req.seed)
    base["train"]["seed"] = req.seed
    base["attack"].update(name=req.attack, attacker_ratio=req.attacker_ratio)
    base["simulation"] = {**base.get("simulation", {}), "n_rounds": req.rounds}
    return ExperimentConfig.model_validate(base)


def trained_updates(out: Path) -> int:
    """How many client updates of the run are trained, from the simulator's own resume files."""
    n = 0
    for p in out.glob("round-*/sim_progress.json"):
        with contextlib.suppress(OSError, ValueError):
            n += len(json.loads(p.read_text()))
    return n


def run_real(job: dict[str, Any], req: LabJobRequest, rep: Reporter) -> dict[str, int]:
    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_rounds
    from delora_client.training.reference import ensure_class_references

    cfg = _real_config(job, req)
    policy = load_policy(job["real_policy"])
    out = Path(job["out_dir"])
    rep.emit(
        0,
        "simulate",
        0.0,
        "loading DistilBERT, data and the global adapter",
        {"type": "round.started", "round": "round-000", "payload": {"n_clients": req.n_clients}},
    )
    s = build_setup(cfg)
    ctx = SimContext.create(cfg, s.exp_dir, s.tokenizer, s.base_with_head, s.data)
    ctx.extra_manifest = {
        "lab": True,
        "mode": "real",
        "simulated": True,
        "lab_request": req.model_dump(),
    }

    done = threading.Event()
    updates = req.n_clients * req.rounds

    def watch() -> None:
        while not done.wait(WATCH_S):
            rep.training(trained_updates(out), updates)

    t = threading.Thread(target=watch, daemon=True)
    t.start()
    try:
        results = simulate_rounds(ctx, s.global0)
    finally:
        done.set()
        t.join()
    rep.training(updates, updates)
    rep.trained = True
    total: dict[str, int] = {}
    for r, res in enumerate(results):
        rdir = Path(res.round_dir)
        rep.emit(
            r,
            "stage1",
            0.5,
            f"{rdir.name}: coordinator class references (cached per global adapter)",
        )
        g_in, _ = load_artifact(rdir / "global_in.safetensors")
        refs = ensure_class_references(cfg, g_in, setup_factory=lambda: s)
        for v, n in _firewall(rep, r, rdir, policy, reference_dir=refs).items():
            total[v] = total.get(v, 0) + n
    return total


def main(job_dir: str) -> int:
    jd = Path(job_dir)
    job = json.loads((jd / "job.json").read_text())
    req = LabJobRequest.model_validate(job["request"])
    rep = Reporter(jd, req.rounds)
    try:
        summary = (
            run_synthetic(job, req, rep) if req.mode == "synthetic" else run_real(job, req, rep)
        )
    except Exception as exc:  # reported to the API; the traceback goes to the job log
        import traceback

        traceback.print_exc()
        (jd / "result.json").write_text(
            json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        )
        return 1
    (jd / "result.json").write_text(json.dumps({"ok": True, "summary": summary}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
