"""Experiment runner (ADR-011): one command runs a named experiment from its config.

    python -m delora_lab.runner --config experiments/configs/e2_detection.yaml

Modes (``sweep.mode``):
* ``detection``: for every (attack, attacker ratio, alpha, seed) variant simulate ONE round
  (resumable), run the firewall once per engine variant, score detection against ground
  truth. Used by E-1, E-2, E-3, E-4 and the noise/sign-flip sanity checks.
* ``vulnerability``: for every (aggregator, attacker ratio) simulate a multi-round chain
  with that aggregator and measure global CTA/ASR after each round (V-1).
* ``comparison``: every aggregator arm (``sweep.aggregators``, default all of
  ``COMPARISON_ARMS``) aggregates the same simulated round of each variant; CTA/ASR of each
  merged adapter, recall and FPR of the arms that exclude clients (P2-08).

Outputs: ``runs/<name>/results.json``, ``results.csv``, ``manifest.json`` and figures under
``docs/results/figures/``.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import time
from pathlib import Path
from typing import Any

from delora_common.config import BACKDOOR_PAYLOADS, ExperimentConfig, load_config
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, write_manifest
from delora_common.policy import FirewallPolicy, load_policy, policy_hash

log = get_logger("lab.runner")
FIG_DIR = Path("docs/results/figures")


def _fmt(x: float) -> str:
    return f"{x:g}"


def variant_id(attack: str, ratio: float, alpha: float, seed: int) -> str:
    """Folder-safe id of one simulated variant."""
    return f"{attack}-r{_fmt(ratio)}-a{_fmt(alpha)}-s{seed}"


def detection_variants(cfg: ExperimentConfig) -> list[dict[str, Any]]:
    """Expand the sweep into concrete (attack, ratio, alpha, seed) variants."""
    sw = cfg.sweep
    attacks = sw.attacks or [cfg.attack.name]
    ratios = sw.attacker_ratios or [cfg.attack.attacker_ratio]
    alphas = sw.dirichlet_alphas or [cfg.data.dirichlet_alpha]
    seeds = sw.seeds or [cfg.data.seed]
    out: list[dict[str, Any]] = []
    for attack, ratio, alpha, seed in itertools.product(attacks, ratios, alphas, seeds):
        if attack == "none":
            ratio = 0.0
        out.append({"attack": attack, "ratio": ratio, "alpha": alpha, "seed": seed})
    # de-duplicate (attack none collapses ratios)
    uniq = {variant_id(v["attack"], v["ratio"], v["alpha"], v["seed"]): v for v in out}
    return list(uniq.values())


def variant_config(cfg: ExperimentConfig, v: dict[str, Any], sim_name: str) -> ExperimentConfig:
    """Config for one variant; its simulation folder is runs/<sim_name>/<variant_id>."""
    vid = variant_id(v["attack"], v["ratio"], v["alpha"], v["seed"])
    return cfg.with_overrides(
        name=f"{sim_name}.{vid}",
        data={"dirichlet_alpha": v["alpha"], "seed": v["seed"]},
        attack={"name": v["attack"], "attacker_ratio": v["ratio"], "selection_seed": 7 + v["seed"]},
        train={"seed": v["seed"]},
    )


def engine_policies(cfg: ExperimentConfig, base: FirewallPolicy) -> dict[str, FirewallPolicy]:
    """Engine variants: 'default', '<representation>/<centring>' pairs (E-4), or
    'policy=<path>' (a complete policy file, e.g. to score v1 and v2 side by side)."""
    if not cfg.sweep.engine_variants:
        return {"default": base}
    out: dict[str, FirewallPolicy] = {}
    for ev in cfg.sweep.engine_variants:
        if ev.startswith("policy="):
            pol = load_policy(ev.split("=", 1)[1])
            out[f"{pol.stage1.decision_rule}@{pol.version}"] = pol
            continue
        rep, cen = ev.split("/")
        out[ev] = base.with_stage1(representation=rep, centring=cen)
    return out


def _sim_dir(cfg: ExperimentConfig, vcfg: ExperimentConfig) -> Path:
    sim_name, vid = vcfg.name.split(".", 1)
    return Path(cfg.runs_dir) / sim_name / vid


def run_detection(cfg: ExperimentConfig, policy: FirewallPolicy) -> list[dict[str, Any]]:
    """Detection-mode experiment. Returns one row per (variant, engine variant)."""
    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_round
    from delora_engine.evaluation.detection import evaluate_experiment, load_labels, stage1_auroc
    from delora_engine.firewall.pipeline import run as run_firewall

    sim_name = cfg.sweep.rounds_from or cfg.name
    out_dir = Path(cfg.runs_dir) / cfg.name
    audit = out_dir / "audit.jsonl"
    engines = engine_policies(cfg, policy)
    rows: list[dict[str, Any]] = []
    for v in detection_variants(cfg):
        vcfg = variant_config(cfg, v, sim_name)
        sdir = _sim_dir(cfg, vcfg)
        rdir = sdir / "round-000"
        t0 = time.perf_counter()
        if not (rdir / "manifest.json").exists():
            s = build_setup(vcfg)
            ctx = SimContext.create(vcfg, sdir, s.tokenizer, s.base_with_head, s.data)
            simulate_round(ctx, 0, s.global0)
        sim_s = time.perf_counter() - t0
        vid = sdir.name
        ref_dir = None
        if any(p.stage1.needs_references or p.attribution is not None for p in engines.values()):
            from delora_client.training.reference import ensure_class_references
            from delora_common.artifacts import load_artifact

            g_in, _ = load_artifact(rdir / "global_in.safetensors")
            ref_dir = ensure_class_references(
                vcfg, g_in, setup_factory=lambda vcfg=vcfg: build_setup(vcfg)
            )
        for etag, pol in engines.items():
            tag = f"{vid}|{etag}"
            primary = sim_name == cfg.name and policy_hash(pol) == policy_hash(policy)
            res = run_firewall(
                rdir, pol, audit_log=audit, run_tag=tag, reference_dir=ref_dir, primary=primary
            )
            met = evaluate_experiment(sdir, audit_path=audit, run_tag=tag)["overall"]
            st = res.stage1
            labels = load_labels(sdir).get("round-000", {}).get("labels", {})
            rep_path = Path(res.report_dir) / "stage1_report.json" if res.report_dir else None
            aucs = {
                f"auroc_{k}": stage1_auroc(rep_path, labels, k)
                if rep_path and rep_path.exists()
                else math.nan
                for k in ("combined", "peer", "spectral", "projected_peer")
            }
            rows.append(
                {
                    "variant": vid,
                    "engine": etag,
                    **v,
                    "policy_version": pol.version,
                    "policy_hash": policy_hash(pol),
                    "spectral_ratio": st.spectral_ratio if st else math.nan,
                    "eigengap": st.eigengap if st else math.nan,
                    "triggered": st.triggered if st else False,
                    "stage1_seconds": st.seconds if st else math.nan,
                    "stage1_dim": st.dim if st else 0,
                    "stage1_memory_bytes": st.memory_bytes if st else 0,
                    "sim_seconds": sim_s,
                    **aucs,
                    **{
                        k: met[k]
                        for k in (
                            "tp",
                            "fp",
                            "fn",
                            "tn",
                            "rejected",
                            "precision",
                            "recall",
                            "f1",
                            "honest_fpr",
                            "skewed_honest_fpr",
                            "n_skewed_honest",
                            "fp_skewed",
                        )
                    },
                    "round_dir": str(rdir),
                    "report_dir": str(res.report_dir) if res.report_dir else None,
                }
            )
            log.info(
                "variant scored",
                extra={k: rows[-1][k] for k in ("variant", "engine", "recall", "honest_fpr")},
            )
    return rows


def run_vulnerability(cfg: ExperimentConfig) -> list[dict[str, Any]]:
    """V-1: multi-round chains per (aggregator, ratio); CTA/ASR after every round."""
    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_rounds
    from delora_engine.aggregation import get_aggregator
    from delora_engine.evaluation.global_eval import evaluate_global

    sw = cfg.sweep
    aggs = sw.aggregators or [cfg.simulation.aggregator]
    ratios = sw.attacker_ratios or [cfg.attack.attacker_ratio]
    rows: list[dict[str, Any]] = []
    base_cfg = cfg.with_overrides(name=f"{cfg.name}.base")
    s = build_setup(base_cfg)
    ev_kw = {"max_length": cfg.train.max_length}
    r0 = evaluate_global(
        s.base, s.spec, s.head, cfg.lora, s.global0, s.tokenizer, s.eval_data, **ev_kw
    )
    for agg, ratio in itertools.product(aggs, ratios):
        vid = f"{agg}-r{_fmt(ratio)}"
        vcfg = cfg.with_overrides(
            name=f"{cfg.name}.{vid}",
            attack={"attacker_ratio": ratio, "name": cfg.attack.name if ratio > 0 else "none"},
            simulation={"aggregator": agg},
        )
        sdir = Path(cfg.runs_dir) / cfg.name / vid
        ctx = SimContext.create(vcfg, sdir, s.tokenizer, s.base_with_head, s.data)
        rows.append({"aggregator": agg, "ratio": ratio, "round": 0, "after": "init", **r0})

        def on_end(
            r: int, _res: Any, global_adapter: Any, agg: str = agg, ratio: float = ratio
        ) -> None:
            m = evaluate_global(
                s.base, s.spec, s.head, cfg.lora, global_adapter, s.tokenizer, s.eval_data, **ev_kw
            )
            rows.append(
                {"aggregator": agg, "ratio": ratio, "round": r + 1, "after": f"round-{r:03d}", **m}
            )
            log.info("v1 round", extra=rows[-1])

        simulate_rounds(
            ctx,
            s.global0,
            aggregator=get_aggregator(agg, beta=cfg.simulation.trimmed_beta),
            on_round_end=on_end,
        )
    return rows


COMPARISON_ARMS = (
    "fedavg",
    "median",
    "trimmed_mean",
    "krum",
    "foolsgold",
    "fltrust",
    "firewall_trimmed_mean",
    "product_mean_svd",
    "firewall_product_mean_svd",
)


def run_comparison(
    cfg: ExperimentConfig, policy: FirewallPolicy, *, out_dir: Path | None = None
) -> list[dict[str, Any]]:
    """P2-08: every arm aggregates the SAME simulated round (identical partitions, seeds and
    updates); CTA and ASR of each merged adapter, and recall and false-positive rate for the arms
    that exclude whole clients (weight 0, or not ALLOWed by the firewall).

    One round per variant, so FoolsGold's history is that round's updates. FedAvg uses equal
    weights (as the ADR-015 arms). ``firewall_trimmed_mean`` and ``firewall_product_mean_svd``
    run the pipeline with the experiment's policy and aggregate the updates it allowed (the
    pipeline runs once per variant and its verdicts are shared). ``product_mean_svd`` is P2-09's
    rank-r SVD of the mean product. FLTrust's server update is the mean of
    the coordinator's class references for the round (adaptation, see
    ``delora_engine.aggregation.baselines``). Ground truth is read here only to score. The audit log
    goes to ``out_dir`` (default ``runs/<name>``).
    """
    import numpy as np

    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_round
    from delora_client.training.reference import ensure_class_references
    from delora_common.artifacts import load_artifact
    from delora_engine.aggregation import RoundContext, aggregate_round, root_update_from_references
    from delora_engine.evaluation.detection import load_labels
    from delora_engine.evaluation.global_eval import evaluate_global
    from delora_engine.firewall.pipeline import load_class_references
    from delora_engine.firewall.pipeline import run as run_firewall

    arms = cfg.sweep.aggregators or list(COMPARISON_ARMS)
    unknown = sorted(set(arms) - set(COMPARISON_ARMS))
    if unknown:
        raise ValueError(f"unknown comparison arms {unknown}; known: {list(COMPARISON_ARMS)}")
    sim_name = cfg.sweep.rounds_from or cfg.name
    out_dir = out_dir or Path(cfg.runs_dir) / cfg.name
    audit = out_dir / "audit.jsonl"
    beta = cfg.simulation.trimmed_beta
    rows: list[dict[str, Any]] = []
    for v in detection_variants(cfg):
        vcfg = variant_config(cfg, v, sim_name)
        sdir = _sim_dir(cfg, vcfg)
        rdir = sdir / "round-000"
        s = build_setup(vcfg)
        if not (rdir / "manifest.json").exists():
            ctx = SimContext.create(vcfg, sdir, s.tokenizer, s.base_with_head, s.data)
            simulate_round(ctx, 0, s.global0)
        g_in, _ = load_artifact(rdir / "global_in.safetensors")
        loaded = [load_artifact(p) for p in sorted((rdir / "updates").glob("*.safetensors"))]
        ids = [meta.client_id for _, meta in loaded]
        ups = [t for t, _ in loaded]
        labels = load_labels(sdir)["round-000"]["labels"]
        attackers = {c for c in ids if labels[c] != "honest"}
        ref_dir = None
        if "fltrust" in arms or policy.stage1.needs_references:
            ref_dir = ensure_class_references(vcfg, g_in, setup_factory=lambda s=s: s)
        ev_kw = {"max_length": cfg.train.max_length}
        before = evaluate_global(
            s.base, s.spec, s.head, cfg.lora, g_in, s.tokenizer, s.eval_data, **ev_kw
        )
        verdicts: tuple[set[str], float] | None = None
        for arm in arms:
            t0 = time.perf_counter()
            excluded: set[str] | None = None
            info: dict[str, float] = {}
            if arm.startswith("firewall_"):
                if verdicts is None:
                    tf = time.perf_counter()
                    res = run_firewall(
                        rdir,
                        policy,
                        audit_log=audit,
                        run_tag=f"{sdir.name}|firewall",
                        reference_dir=ref_dir,
                        primary=False,
                    )
                    verdicts = (set(res.allowed()), time.perf_counter() - tf)
                allowed, fw_s = verdicts
                info["firewall_seconds"] = fw_s
                t0 = time.perf_counter()  # aggregate_seconds excludes the shared firewall run
                excluded = set(ids) - allowed
                kept = [u for c, u in zip(ids, ups, strict=True) if c in allowed]
                kept_ids = [c for c in ids if c in allowed]
                inner = arm.removeprefix("firewall_")
                delta = None
                if kept:
                    kctx = RoundContext(kept_ids, beta=beta, global_adapter=g_in)
                    delta = aggregate_round(inner, kept, kctx)[0]
                    info.update(kctx.info)
            else:
                root = None
                if arm == "fltrust":
                    assert ref_dir is not None
                    root = root_update_from_references(load_class_references(ref_dir, s.spec.name))
                rctx = RoundContext(ids, beta=beta, root_update=root, global_adapter=g_in)
                delta, w = aggregate_round(arm, ups, rctx)
                info.update(rctx.info)
                if w is not None:
                    excluded = {c for c, x in w.items() if x == 0.0}
            agg_s = time.perf_counter() - t0
            g_out = (
                g_in
                if delta is None
                else {k: (g_in[k] + delta[k]).astype(np.float32) for k in g_in}
            )
            m = evaluate_global(
                s.base, s.spec, s.head, cfg.lora, g_out, s.tokenizer, s.eval_data, **ev_kw
            )
            n_att, n_hon = len(attackers), len(ids) - len(attackers)
            row: dict[str, Any] = {
                "variant": sdir.name,
                "arm": arm,
                **v,
                "policy_version": policy.version if arm.startswith("firewall") else None,
                "policy_hash": policy_hash(policy) if arm.startswith("firewall") else None,
                "n_clients": len(ids),
                "n_attackers": n_att,
                "cta_before": before["cta"],
                "asr_before": before["asr"] if v["attack"] in BACKDOOR_PAYLOADS else None,
                "cta": m["cta"],
                "asr": m["asr"] if v["attack"] in BACKDOOR_PAYLOADS else None,
                "excluded_attackers": None if excluded is None else len(excluded & attackers),
                "excluded_honest": None if excluded is None else len(excluded - attackers),
                "recall": None
                if excluded is None or not n_att
                else len(excluded & attackers) / n_att,
                "fpr": None if excluded is None or not n_hon else len(excluded - attackers) / n_hon,
                "aggregate_seconds": agg_s,
                "dropped_energy": info.get("dropped_energy"),
                "firewall_seconds": info.get("firewall_seconds"),
            }
            rows.append(row)
            log.info("comparison arm", extra=row)
    return rows


def write_rows(rows: list[dict[str, Any]], out_dir: Path) -> None:
    """results.json + results.csv."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(rows, indent=1, default=str) + "\n", "utf-8")
    if rows:
        with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", required=True)
    ap.add_argument("--policy", default=None, help="override cfg.policy")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    policy = load_policy(args.policy or cfg.policy)
    t0 = time.perf_counter()
    if cfg.sweep.mode == "vulnerability":
        rows = run_vulnerability(cfg)
    elif cfg.sweep.mode == "comparison":
        rows = run_comparison(cfg, policy)
    else:
        rows = run_detection(cfg, policy)
    out_dir = Path(cfg.runs_dir) / cfg.name
    write_rows(rows, out_dir)
    from delora_lab.figures import experiment_figures

    figs = experiment_figures(cfg, rows, FIG_DIR)
    write_manifest(
        out_dir / "manifest.json",
        build_manifest(
            kind=f"experiment:{cfg.sweep.mode}",
            config={**cfg.model_dump(mode="json"), "config_file": args.config},
            seeds={"train": cfg.train.seed, "data": cfg.data.seed},
            artifacts={
                "results": out_dir / "results.json",
                "policy": args.policy or cfg.policy,
                **{f"figure:{p.name}": p for p in figs},
            },
            timing={"wall": time.perf_counter() - t0},
            results={
                "policy_version": policy.version,
                "policy_hash": policy_hash(policy),
                "rows": len(rows),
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
