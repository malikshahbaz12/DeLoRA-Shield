"""E-5 scaling (I-22): Stage 1 time vs clients per round. Timing only.

    python -m delora_lab.scaling --config experiments/configs/e5_scaling.yaml --clients 5 10 20 40 60

For each client count, simulates ONE all-honest round with the unchanged simulator (resumable:
an existing round is reused) and runs the firewall once with the configured policy. Writes
``runs/<name>/results.json`` rows with ``n_clients`` and ``stage1_seconds`` (the fields the API's
Stage 1 time series reads), plus ``manifest.json``. Detection is not scored: there are no attackers.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import time
from pathlib import Path
from typing import Any

from delora_common.config import load_config
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, write_manifest
from delora_common.policy import load_policy, policy_hash
from delora_lab.runner import write_rows

log = get_logger("lab.scaling")
DEFAULT_COUNTS = (5, 10, 20, 40, 60)


def main(argv: list[str] | None = None) -> None:
    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_round
    from delora_engine.firewall.pipeline import run as run_firewall

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", required=True)
    ap.add_argument("--clients", type=int, nargs="+", default=list(DEFAULT_COUNTS))
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    policy = load_policy(cfg.policy)
    out_dir = Path(cfg.runs_dir) / cfg.name
    audit = out_dir / "audit.jsonl"
    t0 = time.perf_counter()
    rows: list[dict[str, Any]] = []
    for n in args.clients:
        vid = f"none-n{n}-a{cfg.data.dirichlet_alpha:g}-s{cfg.data.seed}"
        vcfg = cfg.with_overrides(name=f"{cfg.name}.{vid}", data={"n_clients": n})
        sdir = out_dir / vid
        rdir = sdir / "round-000"
        ts = time.perf_counter()
        if not (rdir / "manifest.json").exists():
            s = build_setup(vcfg)
            ctx = SimContext.create(vcfg, sdir, s.tokenizer, s.base_with_head, s.data)
            simulate_round(ctx, 0, s.global0)
        sim_s = time.perf_counter() - ts
        ref_dir = None
        if policy.stage1.decision_rule == "v2":  # same reference step as delora_lab.runner
            from delora_client.training.reference import ensure_class_references
            from delora_common.artifacts import load_artifact

            g_in, _ = load_artifact(rdir / "global_in.safetensors")
            ref_dir = ensure_class_references(
                vcfg, g_in, setup_factory=lambda vcfg=vcfg: build_setup(vcfg)
            )
        res = run_firewall(
            rdir,
            policy,
            audit_log=audit,
            run_tag=f"{vid}|default",
            reference_dir=ref_dir,
            primary=True,
        )
        st = res.stage1
        rows.append(
            {
                "variant": vid,
                "engine": "default",
                "attack": "none",
                "ratio": 0.0,
                "alpha": cfg.data.dirichlet_alpha,
                "seed": cfg.data.seed,
                "n_clients": n,
                "policy_version": policy.version,
                "policy_hash": policy_hash(policy),
                "stage1_seconds": st.seconds if st else math.nan,
                "stage1_dim": st.dim if st else 0,
                "stage1_memory_bytes": st.memory_bytes if st else 0,
                "sim_seconds": sim_s,
                "round_dir": str(rdir),
            }
        )
        log.info(
            "scaling point", extra={"n_clients": n, "stage1_seconds": rows[-1]["stage1_seconds"]}
        )
    write_rows(rows, out_dir)
    write_manifest(
        out_dir / "manifest.json",
        build_manifest(
            kind="experiment:scaling",
            config={
                **cfg.model_dump(mode="json"),
                "config_file": args.config,
                "clients": args.clients,
            },
            seeds={"train": cfg.train.seed, "data": cfg.data.seed},
            artifacts={"results": out_dir / "results.json", "policy": cfg.policy},
            timing={"wall": time.perf_counter() - t0},
            results={
                "policy_version": policy.version,
                "policy_hash": policy_hash(policy),
                "rows": len(rows),
                "cpu": platform.processor() or platform.machine(),
                "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
            },
        ),
    )
    print(
        json.dumps(
            {
                "experiment": cfg.name,
                "rows": len(rows),
                "wall_s": round(time.perf_counter() - t0, 1),
            }
        )
    )


if __name__ == "__main__":
    main()
