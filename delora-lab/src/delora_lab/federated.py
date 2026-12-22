"""Federated experiment runner for GPU hosts (P1-07, ADR-018).

    python -m delora_lab.federated --config experiments/configs/p1_tinyllama_attack.yaml

Runs ``simulation.n_rounds`` rounds of the full loop, each starting from the previous global
adapter:

    simulate (clients train)  ->  class references (policy v2 only)  ->  firewall
    ->  aggregate the ALLOWed updates (``simulation.aggregator``)  ->  evaluate the new global

The output is the standard run folder the API reads (``runs/<name>/round-NNN/``, ``audit.jsonl``,
``_labels/``) plus ``federated_state.json`` (the per-round checkpoint), ``results.json``,
``results.csv`` and ``manifest.json``. An interrupted run started again with the same config
resumes: completed rounds are skipped (their ``global_out`` is verified by sha256), and inside
the interrupted round the simulator skips clients whose update already exists. A round whose
firewall already ran is not run again (its verdicts are read back), so the audit log never holds
duplicates.

Host rule: a model whose registry entry says ``gpu_required`` (tinyllama) is refused unless CUDA
is available.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.config import ExperimentConfig, load_config
from delora_common.hashing import sha256_file
from delora_common.hosts import HostError, training_device
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, environment, write_manifest
from delora_common.policy import FirewallPolicy, load_policy, policy_hash
from delora_common.schemas import Verdict, VerdictRecord

log = get_logger("lab.federated")
STATE_FILE = "federated_state.json"
STAGE2_DIR = "_stage2"  # Stage 2 history of the run (ADR-019), one folder per policy tag


def check_host(cfg: ExperimentConfig, *, cuda_available: bool | None = None) -> str:
    """Resolve the training device; refuse a ``gpu_required`` model without CUDA."""
    return training_device(cfg.model, cfg.train.device, cuda=cuda_available)


def accelerator_info() -> dict[str, Any]:
    """torch, CUDA and GPU description for the manifest (measured on the host that ran)."""
    import torch

    info: dict[str, Any] = {"torch": torch.__version__, "cuda": torch.version.cuda}
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        info.update(gpu=props.name, gpu_memory_bytes=int(props.total_memory))
    return info


def _reset_peak_memory() -> None:
    import torch

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()


def _peak_memory() -> int | None:
    """Peak CUDA memory allocated by torch in this round (None on CPU)."""
    import torch

    return int(torch.cuda.max_memory_allocated()) if torch.cuda.is_available() else None


def _read_state(path: Path) -> dict[str, Any]:
    if path.exists():
        return dict(json.loads(path.read_text(encoding="utf-8")))
    return {"rounds": []}


def _write_state(path: Path, state: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves a half-written checkpoint


def _firewall_records(
    rdir: Path, policy: FirewallPolicy, audit: Path, reference_dir: Path | None
) -> list[VerdictRecord]:
    """Verdicts of the round's primary firewall run; read back if it already ran."""
    from delora_engine.firewall import pipeline

    done = rdir / "firewall" / pipeline.policy_tag(policy) / "verdicts.json"
    if done.exists() and (rdir / "round_result.json").exists():
        log.info("resume: firewall already ran", extra={"round": rdir.name})
        raw = json.loads(done.read_text(encoding="utf-8"))
        return [VerdictRecord.model_validate(r) for r in raw]
    res = pipeline.run(
        rdir,
        policy,
        audit_log=audit,
        reference_dir=reference_dir,
        primary=True,
        stage2_root=rdir.parent / STAGE2_DIR if policy.stage2 is not None else None,
    )
    return res.records


def run_federated(
    cfg: ExperimentConfig,
    policy: FirewallPolicy,
    *,
    setup_factory: Callable[[], Any] | None = None,
    cuda_available: bool | None = None,
    stop_after_round: int | None = None,
) -> list[dict[str, Any]]:
    """Run (or resume) the federated loop; return one row per round.

    Args:
        setup_factory: returns an ``ExperimentSetup``-like object (tests inject a small one);
            default :func:`delora_client.setup.build_setup`.
        stop_after_round: stop after this round index (tests use it to simulate an interruption).
    """
    from delora_client.simulation.round import SimContext, simulate_round
    from delora_client.training.delta import apply_delta
    from delora_engine.aggregation import get_aggregator
    from delora_engine.evaluation.global_eval import evaluate_global

    if policy.model != cfg.model:
        raise ValueError(f"policy is for {policy.model!r} but the config trains {cfg.model!r}")
    device = check_host(cfg, cuda_available=cuda_available)
    if setup_factory is None:
        from delora_client.setup import build_setup

        def setup_factory() -> Any:
            return build_setup(cfg)

    exp = Path(cfg.runs_dir) / cfg.name
    exp.mkdir(parents=True, exist_ok=True)
    state_path = exp / STATE_FILE
    state = _read_state(state_path)
    s = setup_factory()
    ctx = SimContext.create(cfg, exp, s.tokenizer, s.base_with_head, s.data)
    ctx.extra_manifest = {**ctx.extra_manifest, "federated": True, "device": device}
    agg = get_aggregator(cfg.simulation.aggregator, beta=cfg.simulation.trimmed_beta)
    audit = exp / "audit.jsonl"
    ev = {"max_length": cfg.train.max_length}

    global_adapter: TensorDict = s.global0
    done = {int(r["round"]): r for r in state["rounds"]}
    for r in sorted(done):
        out = exp / f"round-{r:03d}" / "global_out.safetensors"
        if not out.exists() or sha256_file(out) != done[r]["global_out_sha256"]:
            raise RuntimeError(f"checkpoint of round {r} does not match {out}; refusing to resume")
        global_adapter, _ = load_artifact(out)

    rows = [dict(done[r]["row"]) for r in sorted(done)]
    if not done:
        r0 = evaluate_global(
            s.base, s.spec, s.head, cfg.lora, s.global0, s.tokenizer, s.eval_data, **ev
        )
        state["initial"] = r0
        _write_state(state_path, state)

    for r in range(cfg.simulation.n_rounds):
        if r in done:
            continue
        _reset_peak_memory()
        t0 = time.perf_counter()
        res = simulate_round(ctx, r, global_adapter)
        t_sim = time.perf_counter() - t0
        refs: Path | None = None
        if policy.stage1.needs_references:
            from delora_client.training.reference import ensure_class_references

            refs = ensure_class_references(cfg, global_adapter, setup_factory=lambda: s)
        t1 = time.perf_counter()
        records = _firewall_records(res.round_dir, policy, audit, refs)
        t_fw = time.perf_counter() - t1
        allowed = sorted(rec.client_id for rec in records if rec.verdict == Verdict.ALLOW)
        if allowed:
            delta = agg(
                [res.deltas[c] for c in allowed], [float(res.n_samples[c]) for c in allowed]
            )
            global_adapter = apply_delta(global_adapter, delta)
        else:  # nothing merged: the global adapter carries over unchanged
            log.warning("no ALLOWed updates; global unchanged", extra={"round": res.round_id})
        gmeta = build_metadata(
            global_adapter,
            client_id="coordinator",
            round_id=res.round_id,
            model_spec=s.spec.name,
            lora_r=cfg.lora.r,
            lora_alpha=cfg.lora.alpha,
            kind="global_adapter",
        )
        out = save_artifact(res.round_dir / "global_out.safetensors", global_adapter, gmeta)
        t2 = time.perf_counter()
        metrics = evaluate_global(
            s.base, s.spec, s.head, cfg.lora, global_adapter, s.tokenizer, s.eval_data, **ev
        )
        counts = {v.value: sum(rec.verdict == v for rec in records) for v in Verdict}
        row = {
            "round": r,
            "round_id": res.round_id,
            **counts,
            "merged": len(allowed),
            **metrics,
            "simulate_s": t_sim,
            "firewall_s": t_fw,
            "evaluate_s": time.perf_counter() - t2,
            "peak_gpu_bytes": _peak_memory(),
        }
        rows.append(row)
        state["rounds"].append(
            {"round": r, "global_out_sha256": sha256_file(out), "allowed": allowed, "row": row}
        )
        _write_state(state_path, state)
        log.info("federated round complete", extra={k: row[k] for k in ("round_id", "merged")})
        if stop_after_round is not None and r >= stop_after_round:
            break
    return rows


def write_outputs(
    cfg: ExperimentConfig,
    policy: FirewallPolicy,
    rows: list[dict[str, Any]],
    *,
    config_file: str,
    wall: float,
) -> Path:
    """results.json, results.csv and the run manifest."""
    from delora_lab.runner import write_rows

    exp = Path(cfg.runs_dir) / cfg.name
    write_rows(rows, exp)
    state = _read_state(exp / STATE_FILE)
    return write_manifest(
        exp / "manifest.json",
        build_manifest(
            kind="experiment:federated",
            config={**cfg.model_dump(mode="json"), "config_file": config_file},
            seeds={"train": cfg.train.seed, "data": cfg.data.seed},
            artifacts={"results": exp / "results.json", "state": exp / STATE_FILE},
            timing={"wall": wall},
            results={
                "policy_version": policy.version,
                "policy_hash": policy_hash(policy),
                "rounds_completed": len(rows),
                "rounds_planned": cfg.simulation.n_rounds,
                "initial": state.get("initial"),
                "environment": {**environment(), **accelerator_info()},
            },
        ),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", required=True)
    ap.add_argument("--policy", default=None, help="override cfg.policy")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    policy = load_policy(args.policy or cfg.policy)
    t0 = time.perf_counter()
    try:
        rows = run_federated(cfg, policy)
    except HostError as exc:
        print(f"error: {exc}")
        return 2
    path = write_outputs(cfg, policy, rows, config_file=args.config, wall=time.perf_counter() - t0)
    print(json.dumps({"experiment": cfg.name, "rounds": len(rows), "manifest": str(path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
