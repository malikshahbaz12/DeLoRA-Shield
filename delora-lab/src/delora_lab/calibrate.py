"""Null calibration of Stage 1 thresholds from all-honest rounds (E-1, ADR-010).

    python -m delora_lab.calibrate --experiment e1_null --seeds 0 1 2

tau_ratio  = max(q-quantile of the null spectral ratios, MP reference edge) + margin
tau_peer     = q-quantile of the null per-client peer scores + margin
tau_spectral = q-quantile of the null per-client spectral scores + margin
tau_projected_peer = q-quantile of the null label-skew-projected peer scores + margin
             (decision rule v2, ADR-012; only when the rounds were scored with v2)

A federated run (``python -m delora_lab.federated``, P1-11: the TinyLlama clean calibration run)
is read with ``--federated-run runs/<run>``: every round's Stage 1 report is one null round, the
run's ``train.seed`` is its seed, and the run must be all honest (``attack.name: none``).

Only the calibration seeds are used; the remaining E-1 seeds are the held-out check of the
false-alarm rate. Writes runs/<experiment>/calibration.json. The policy file is NOT edited by
this tool: a human copies the values into a new policy version (ADR-007).

P2-03 norm bound and alignment checks (ADR-021):

    python -m delora_lab.calibrate --norm-alignment --experiment e1_null --seeds 0 1 2

re-scores the experiment's all-honest rounds of the calibration seeds through the firewall
pipeline with an in-memory measuring policy (the base policy with both checks on and thresholds
at +/-infinity, so nothing can fire; never written to a file), then

tau_norm_z          = q-quantile of the null robust norm z-scores + margin
tau_align_reference = (1-q)-quantile of the null cosines to the mean reference direction - margin
tau_align_cohort    = (1-q)-quantile of the null leave-one-out cohort cosines - margin

and writes runs/<experiment>/calibration_norm_alignment.json. The coordinator's class references
must already exist (they do for rounds scored with decision rule v2); this tool never trains.
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from delora_common.policy import FirewallPolicy, load_policy, policy_hash


def calibrate(
    rows: list[dict[str, Any]], seeds: list[int], *, q: float = 0.99, margin: float = 0.02
) -> dict[str, Any]:
    """Compute thresholds from detection rows of an all-honest experiment."""
    ratios: list[float] = []
    peer: list[float] = []
    spectral: list[float] = []
    mp: list[float] = []
    proj: list[float] = []
    p2_03: dict[str, list[float]] = {"norm_z": [], "align_reference": [], "align_cohort": []}
    used: list[str] = []
    proj_seen: set[str] = set()
    for r in rows:
        if r["seed"] not in seeds or r["attack"] != "none" or not r.get("report_dir"):
            continue
        rep = json.loads((Path(r["report_dir"]) / "stage1_report.json").read_text())
        if rep.get("projected_peer") and r["variant"] not in proj_seen:
            proj.extend(rep["projected_peer"].values())
            proj_seen.add(r["variant"])
        if r["variant"] in used:  # same round scored by several engines: count it once
            continue
        for key, vals in p2_03.items():  # ADR-021 scores, when the round was scored with them
            vals.extend(rep.get(key, {}).values())
        ratios.append(rep["spectral_ratio"])
        peer.extend(rep["peer"].values())
        spectral.extend(rep["spectral"].values())
        mp.append(rep["mp_ratio_edge"])
        used.append(r["variant"])
    if not ratios:
        raise ValueError("no all-honest rounds for the requested seeds")
    qr = float(np.quantile(ratios, q))
    qp = float(np.quantile(peer, q))
    qs = float(np.quantile(spectral, q))
    out_proj: dict[str, Any] = {}
    if proj:
        qpp = float(np.quantile(proj, q))
        out_proj = {
            "null_projected_peer": {"min": min(proj), "max": max(proj), "q": qpp},
            "tau_projected_peer": round(qpp + margin, 4),
        }
    out_p2_03: dict[str, Any] = {}
    if p2_03["norm_z"] and p2_03["align_reference"]:
        na = calibrate_norm_alignment({"rounds": used, **p2_03}, q=q, margin=margin)
        out_p2_03 = {
            k: na[k]
            for k in (
                "null_norm_z",
                "null_align_reference",
                "null_align_cohort",
                "tau_norm_z",
                "tau_align_reference",
                "tau_align_cohort",
            )
        }
    return {
        "quantile": q,
        "margin": margin,
        "rounds_used": used,
        "n_rounds": len(ratios),
        "n_client_scores": len(peer),
        "null_spectral_ratio": {"min": min(ratios), "max": max(ratios), "q": qr},
        "null_peer": {"min": min(peer), "max": max(peer), "q": qp},
        "null_spectral": {"min": min(spectral), "max": max(spectral), "q": qs},
        "mp_ratio_edge_max": max(mp),
        "tau_ratio": round(min(0.99, qr + margin), 4),
        "tau_peer": round(qp + margin, 4),
        "tau_spectral": round(min(0.99, qs + margin), 4),
        **out_proj,
        **out_p2_03,
    }


def version_in_use(policies_dir: Path, version: str, *, except_file: Path) -> Path | None:
    """The policy file in ``policies_dir`` (other than ``except_file``) that already uses ``version``.

    The API serves one policy per version across the whole directory (ADR-007), so a version
    is never reused by a second file.
    """
    for p in sorted(policies_dir.glob("*.yaml")):
        if p.resolve() == except_file.resolve():
            continue
        if load_policy(p).version == version:
            return p
    return None


def calibrated_policy_yaml(
    base_text: str, res: dict[str, Any], *, version: str, source: str, enable_checks: bool
) -> str:
    """A new version of a measurement policy file with the calibrated thresholds filled in.

    ``base_text`` is the current YAML of the policy the calibration run used. Its stage0 section
    and Stage 1 settings are kept; the thresholds, the decision rule (v2 when the run reported
    projected peer scores) and the ADR-021 check flags are replaced, and the method and null
    statistics are written as comments (ADR-007: the policy records how it was calibrated).
    """
    import yaml

    from delora_common.policy import FirewallPolicy

    data = yaml.safe_load(base_text)
    s1 = data["stage1"]
    s1.update(
        tau_ratio=res["tau_ratio"], tau_peer=res["tau_peer"], tau_spectral=res["tau_spectral"]
    )
    if "tau_projected_peer" in res:
        s1.update(decision_rule="v2", tau_projected_peer=res["tau_projected_peer"])
    if "tau_norm_z" in res:
        s1.update(
            norm_bound=enable_checks,
            tau_norm_z=res["tau_norm_z"],
            alignment=enable_checks,
            tau_align_reference=res["tau_align_reference"],
            tau_align_cohort=res["tau_align_cohort"],
        )
    else:
        s1.update(norm_bound=False, tau_norm_z=None, alignment=False)
        s1.update(tau_align_reference=None, tau_align_cohort=None)
    data["version"] = version
    FirewallPolicy.model_validate(data)  # refuse to write an invalid policy
    q, m = res["quantile"], res["margin"]

    def stat(key: str) -> str:
        st = res[key]
        return f"min {st['min']:.4f}, max {st['max']:.4f}, quantile {st['q']:.4f}"

    lines = [
        f"# Firewall policy {version} for {data['model']} (ADR-007), calibrated by",
        f"#   python -m delora_lab.calibrate --federated-run {source} --q {q} --margin {m}",
        f"# on {res['n_rounds']} all-honest rounds ({res['n_client_scores']} client scores) of the "
        "clean run.",
        f"# Upper thresholds = {q} quantile + {m}; alignment thresholds = {1 - q:.2f} quantile - "
        f"{m}.",
        f"# Null spectral ratio: {stat('null_spectral_ratio')}.",
        f"# Null peer: {stat('null_peer')}. Null spectral: {stat('null_spectral')}.",
    ]
    if "null_projected_peer" in res:
        lines.append(f"# Null projected peer (rule v2): {stat('null_projected_peer')}.")
    if "null_norm_z" in res:
        lines += [
            f"# Null norm z: {stat('null_norm_z')}.",
            f"# Null cosine to the reference direction: {stat('null_align_reference')}.",
            f"# Null leave-one-out cohort cosine: {stat('null_align_cohort')}.",
            f"# ADR-021 checks {'enabled' if enable_checks else 'recorded but disabled'}.",
        ]
    body = yaml.safe_dump(data, sort_keys=False, default_flow_style=False)
    old_log = [ln for ln in base_text.splitlines() if ln.startswith("# 0.") or ln.startswith("#  ")]
    log = [
        "",
        "# Changelog",
        f"# {version}  calibrated on {source} (see the header).",
        *[ln for ln in old_log if not ln.startswith("# Changelog")],
    ]
    return "\n".join([*lines, body.rstrip("\n"), *log]) + "\n"


def federated_rows(run_dir: Path) -> tuple[list[dict[str, Any]], int]:
    """Calibration rows of a federated run (one per round with a Stage 1 report) and its seed.

    Raises ValueError unless the run is all honest: thresholds are fitted on null rounds only.
    """
    manifest = json.loads((run_dir / "manifest.json").read_text())
    cfg = manifest["config"]
    if cfg["attack"]["name"] != "none":
        raise ValueError(
            f"{run_dir.name} has attack {cfg['attack']['name']!r}; calibrate on a clean run"
        )
    seed = int(cfg["train"]["seed"])
    rows: list[dict[str, Any]] = []
    for rdir in sorted(run_dir.glob("round-*")):
        reports = sorted(rdir.glob("firewall/*/stage1_report.json"))
        if not reports:
            continue
        rows.append(
            {
                "seed": seed,
                "attack": "none",
                "variant": rdir.name,
                "report_dir": str(reports[0].parent),
            }
        )
    return rows, seed


def measuring_policy(base: FirewallPolicy) -> FirewallPolicy:
    """``base`` with both P2-03 checks computed but unable to fire (calibration only)."""
    return base.with_stage1(
        norm_bound=True,
        tau_norm_z=math.inf,
        alignment=True,
        tau_align_reference=-math.inf,
        tau_align_cohort=-math.inf,
    )


def norm_alignment_null_scores(
    exp_dir: Path, seeds: list[int], base: FirewallPolicy
) -> dict[str, Any]:
    """Per-client P2-03 scores of the all-honest rounds of ``seeds`` in an experiment folder."""
    from delora_client.training.reference import reference_dir
    from delora_common.artifacts import load_artifact
    from delora_common.config import ExperimentConfig
    from delora_engine.firewall.pipeline import run as run_firewall
    from delora_lab.runner import variant_config

    manifest = json.loads((exp_dir / "manifest.json").read_text())
    raw_cfg = {k: v for k, v in manifest["config"].items() if k != "config_file"}
    cfg = ExperimentConfig.model_validate(raw_cfg)
    sim_name = cfg.sweep.rounds_from or cfg.name
    pol = measuring_policy(base)
    rows = json.loads((exp_dir / "results.json").read_text())
    seen: set[str] = set()
    out: dict[str, Any] = {"rounds": [], "norm_z": [], "align_reference": [], "align_cohort": []}
    with tempfile.TemporaryDirectory() as tmp:
        for r in sorted(rows, key=lambda r: r["variant"]):
            if r["seed"] not in seeds or r["attack"] != "none" or r["variant"] in seen:
                continue
            seen.add(r["variant"])
            v = {k: r[k] for k in ("attack", "ratio", "alpha", "seed")}
            vcfg = variant_config(cfg, v, sim_name)
            rdir = Path(cfg.runs_dir) / sim_name / r["variant"] / "round-000"
            g_in, _ = load_artifact(rdir / "global_in.safetensors")
            ref = reference_dir(vcfg, g_in)
            if not ref.is_dir():
                raise FileNotFoundError(
                    f"no class references for {r['variant']} at {ref}: score the experiment "
                    "with decision rule v2 first (this tool does not train)"
                )
            res = run_firewall(
                rdir,
                pol,
                audit_log=Path(tmp) / "audit.jsonl",
                write_report=False,
                reference_dir=ref,
                primary=False,
            )
            if res.stage1 is None:
                raise ValueError(f"{r['variant']}: Stage 1 did not run")
            out["rounds"].append(r["variant"])
            for key in ("norm_z", "align_reference", "align_cohort"):
                out[key].extend(getattr(res.stage1, key).values())
    if not out["rounds"]:
        raise ValueError("no all-honest rounds for the requested seeds")
    return out


def calibrate_norm_alignment(
    scores: dict[str, Any], *, q: float = 0.99, margin: float = 0.02
) -> dict[str, Any]:
    """Thresholds of the P2-03 checks from null scores (upper tail for z, lower for cosines)."""

    if not scores["rounds"] or not scores["norm_z"]:
        raise ValueError("no all-honest rounds for the requested seeds")

    def stats(vals: list[float], qq: float) -> dict[str, float]:
        return {"min": min(vals), "max": max(vals), "q": float(np.quantile(vals, qq))}

    z = stats(scores["norm_z"], q)
    ar = stats(scores["align_reference"], 1.0 - q)
    ac = stats(scores["align_cohort"], 1.0 - q)
    return {
        "quantile": q,
        "margin": margin,
        "rounds_used": scores["rounds"],
        "n_rounds": len(scores["rounds"]),
        "n_client_scores": len(scores["norm_z"]),
        "null_norm_z": z,
        "null_align_reference": ar,
        "null_align_cohort": ac,
        "tau_norm_z": round(z["q"] + margin, 4),
        "tau_align_reference": round(ar["q"] - margin, 4),
        "tau_align_cohort": round(ac["q"] - margin, 4),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--experiment", default="e1_null")
    ap.add_argument("--runs-dir", default="runs")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--q", type=float, default=0.99)
    ap.add_argument("--margin", type=float, default=0.02)
    ap.add_argument("--federated-run", type=Path, default=None, help="a clean federated run folder")
    ap.add_argument(
        "--norm-alignment",
        action="store_true",
        help="calibrate the P2-03 norm bound and alignment checks (ADR-021)",
    )
    ap.add_argument(
        "--policy",
        type=Path,
        default=Path("policies/default.yaml"),
        help="base policy for --norm-alignment (its other Stage 1 settings are kept)",
    )
    ap.add_argument(
        "--write-policy",
        type=Path,
        default=None,
        help="with --federated-run: write the calibrated thresholds into this policy file "
        "(the measurement policy the run used) as --version",
    )
    ap.add_argument("--version", default=None, help="version of the policy --write-policy writes")
    ap.add_argument(
        "--enable-checks",
        action="store_true",
        help="with --write-policy: enable the ADR-021 checks (default: values recorded, off)",
    )
    args = ap.parse_args(argv)
    if args.norm_alignment:
        exp = Path(args.runs_dir) / args.experiment
        base = load_policy(args.policy)
        scores = norm_alignment_null_scores(exp, args.seeds, base)
        res = calibrate_norm_alignment(scores, q=args.q, margin=args.margin)
        res.update(
            {
                "experiment": args.experiment,
                "seeds": args.seeds,
                "base_policy": str(args.policy),
                "base_policy_version": base.version,
                "base_policy_hash": policy_hash(base),
                "alignment_trim": base.stage1.alignment_trim,
            }
        )
        (exp / "calibration_norm_alignment.json").write_text(
            json.dumps(res, indent=2) + "\n", "utf-8"
        )
        print(json.dumps(res, indent=2))
        return
    if args.federated_run is not None:
        exp = args.federated_run
        rows, seed = federated_rows(exp)
        res = calibrate(rows, [seed], q=args.q, margin=args.margin)
        res["source_run"] = exp.name
        if args.write_policy is not None:
            if not args.version:
                raise SystemExit("--write-policy needs --version")
            clash = version_in_use(
                args.write_policy.parent, args.version, except_file=args.write_policy
            )
            if clash is not None:
                raise SystemExit(f"version {args.version} is already used by {clash}")
            text = calibrated_policy_yaml(
                args.write_policy.read_text(encoding="utf-8"),
                res,
                version=args.version,
                source=str(exp),
                enable_checks=args.enable_checks,
            )
            args.write_policy.write_text(text, encoding="utf-8")
            print(f"wrote {args.write_policy} ({args.version})")
    else:
        exp = Path(args.runs_dir) / args.experiment
        rows = json.loads((exp / "results.json").read_text())
        res = calibrate(rows, args.seeds, q=args.q, margin=args.margin)
    (exp / "calibration.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
