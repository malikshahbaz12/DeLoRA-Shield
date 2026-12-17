"""Fit the attack-attribution rules on development rounds (P2-04, ADR-017).

    python -m delora_lab.attribution_fit --policy policies/norm_alignment.yaml \\
        --dev e1_null e2_detection untargeted_dev --seeds 0 1 2

For every round of the named experiments whose seed is a development seed, the features of ALL
clients are computed with the engine's own ``compute_features`` (the same code the firewall runs)
and paired with the simulator's labels; ``delora_engine.evaluation.attribution.fit_rules`` then
fits the thresholds (Youden's J per condition, conditions with J below 0.5 dropped, robust honest
scales). Writes ``runs/_attribution/fit_dev.json``. With ``--write-policy PATH --version X`` it
also writes the base policy plus the fitted ``attribution`` section as a new policy version
(ADR-007; a version another policy file uses is refused). Held-out seeds are refused.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from delora_common.artifacts import load_artifact
from delora_common.policy import load_policy, policy_hash
from delora_common.registry import get_spec

HELD_OUT_SEEDS = frozenset({3, 4, 5, 6, 7})  # E-1/E-2/E-3 and P2-03 held-out seeds


def round_inputs(exp_dir: Path) -> list[dict[str, Any]]:
    """One entry per distinct round of an experiment: variant row, round dir, reference dir."""
    from delora_client.training.reference import reference_dir
    from delora_common.config import ExperimentConfig
    from delora_lab.runner import variant_config

    manifest = json.loads((exp_dir / "manifest.json").read_text())
    cfg = ExperimentConfig.model_validate(
        {k: v for k, v in manifest["config"].items() if k != "config_file"}
    )
    sim_name = cfg.sweep.rounds_from or cfg.name
    rows = json.loads((exp_dir / "results.json").read_text())
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in sorted(rows, key=lambda r: r["variant"]):
        if r["variant"] in seen:
            continue
        seen.add(r["variant"])
        v = {k: r[k] for k in ("attack", "ratio", "alpha", "seed")}
        sim = Path(cfg.runs_dir) / sim_name / r["variant"]
        rdir = sim / "round-000"
        g_in, _ = load_artifact(rdir / "global_in.safetensors")
        out.append(
            {
                **v,
                "variant": r["variant"],
                "sim_dir": sim,
                "round_dir": rdir,
                "reference_dir": reference_dir(variant_config(cfg, v, sim_name), g_in),
                "global_adapter": g_in,
            }
        )
    return out


def development_samples(
    experiments: list[Path], seeds: list[int], policy_path: Path
) -> tuple[list[Any], list[tuple[float, bool]], list[str]]:
    """Labelled features of every client of the development rounds, and the client pairs."""
    from delora_engine.evaluation.attribution import labelled_round
    from delora_engine.evaluation.detection import load_labels
    from delora_engine.firewall.attribution import compute_features
    from delora_engine.firewall.pipeline import load_class_references

    if HELD_OUT_SEEDS & set(seeds):
        raise ValueError(f"seeds {sorted(HELD_OUT_SEEDS & set(seeds))} are held out")
    pol = load_policy(policy_path)
    spec = get_spec(pol.model)
    clients: list[Any] = []
    pairs: list[tuple[float, bool]] = []
    used: list[str] = []
    for exp in experiments:
        for rnd in round_inputs(exp):
            if rnd["seed"] not in seeds:
                continue
            files = sorted((rnd["round_dir"] / "updates").glob("*.safetensors"))
            loaded = [load_artifact(p) for p in files]
            ids = [meta.client_id for _, meta in loaded]
            ups = [t for t, _ in loaded]
            refs = load_class_references(rnd["reference_dir"], spec.name)
            rf = compute_features(
                ids,
                ups,
                spec,
                lora_r=pol.lora_r,
                lora_alpha=loaded[0][1].lora_alpha,
                global_adapter=rnd["global_adapter"],
                references=refs,
                trim=pol.stage1.alignment_trim,
                peer_neighbours=pol.stage1.peer_neighbours,
            )
            labels = load_labels(rnd["sim_dir"])["round-000"]["labels"]
            c, p = labelled_round(rf, labels)
            clients += c
            pairs += p
            used.append(f"{exp.name}/{rnd['variant']}")
    if not used:
        raise ValueError("no development rounds found")
    return clients, pairs, used


POLICY_KEYS = (
    "noise_norm_z",
    "noise_eff_rank",
    "noise_cos_abs",
    "flip_cos_reference",
    "flip_cos_trimmed",
    "flip_norm_abs_z",
    "backdoor_eff_rank",
    "backdoor_projected_peer",
    "backdoor_concentration",
    "ring_cos",
    "scales",
    "top_layers",
    "fitted_on",
)


def attribution_policy_yaml(
    base_text: str, res: dict[str, Any], *, version: str, base_label: str = "the base policy"
) -> str:
    """The base policy's text with a new version, the fitted ``attribution`` section appended
    and a changelog line; validated by loading it."""
    import re

    import yaml

    from delora_common.policy import FirewallPolicy

    body, sep, changelog = base_text.partition("\n# Changelog\n")
    body, n = re.subn(r'^version: "[^"]+"', f'version: "{version}"', body, count=1, flags=re.M)
    if n != 1:
        raise ValueError("base policy has no version line")
    section = {"attribution": {k: res[k] for k in POLICY_KEYS}}
    fit_lines = "\n".join(
        f"#   {k}: threshold {v.get('threshold', res.get(k))}, J {v['youden_j']}, "
        f"{'kept' if v.get('kept', True) else 'DROPPED (J < 0.5)'}"
        for k, v in res["fit"].items()
    )
    block = (
        "\n# Attack attribution (P2-04, ADR-017): `python -m delora_lab.attribution_fit` on the\n"
        f"# development seeds only. {res['fitted_on']}.\n# Youden J per condition:\n{fit_lines}\n"
        + yaml.safe_dump(section, sort_keys=False, default_flow_style=False)
    )
    head = (
        f"# Policy {version} = {base_label} plus the attack-attribution rules below (P2-04,\n"
        "# ADR-017). Attribution never changes a verdict; the lines that follow are the base's.\n"
    )
    text = head + body.rstrip("\n") + "\n" + block
    if sep:
        text += (
            sep
            + f"# {version}  attribution rules added (P2-04); detection unchanged.\n"
            + changelog
        )
    FirewallPolicy.model_validate(yaml.safe_load(text))
    return text


def main(argv: list[str] | None = None) -> None:
    from delora_engine.evaluation.attribution import MIN_YOUDEN_J, fit_rules

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--policy", type=Path, default=Path("policies/norm_alignment.yaml"))
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    ap.add_argument("--dev", nargs="+", default=["e1_null", "e2_detection", "untargeted_dev"])
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--out", type=Path, default=Path("runs/_attribution/fit_dev.json"))
    ap.add_argument("--write-policy", type=Path, default=None, help="new policy file to write")
    ap.add_argument("--version", default=None, help="version of the policy --write-policy writes")
    args = ap.parse_args(argv)
    if args.write_policy is not None:
        from delora_lab.calibrate import version_in_use

        if not args.version:
            raise SystemExit("--write-policy needs --version")
        clash = version_in_use(
            args.write_policy.parent, args.version, except_file=args.write_policy
        )
        if clash is not None:
            raise SystemExit(f"version {args.version} is already used by {clash}")
    clients, pairs, used = development_samples(
        [args.runs_dir / e for e in args.dev], args.seeds, args.policy
    )
    counts: dict[str, int] = {}
    for c in clients:
        counts[c.label] = counts.get(c.label, 0) + 1
    fitted_on = (
        f"Youden J per condition (dropped below {MIN_YOUDEN_J}), robust honest scales; "
        f"development seeds {args.seeds} of {', '.join(args.dev)} ({len(used)} rounds, "
        f"{len(clients)} clients)"
    )
    res = fit_rules(clients, pairs, fitted_on=fitted_on)
    pol = load_policy(args.policy)
    res.update(
        {
            "rounds_used": used,
            "label_counts": counts,
            "base_policy": str(args.policy),
            "base_policy_version": pol.version,
            "base_policy_hash": policy_hash(pol),
        }
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    print(json.dumps(res, indent=2))
    if args.write_policy is not None:
        pol0 = load_policy(args.policy)
        text = attribution_policy_yaml(
            args.policy.read_text("utf-8"),
            res,
            version=args.version,
            base_label=f"{args.policy} ({pol0.version})",
        )
        args.write_policy.write_text(text, "utf-8")
        print(f"wrote {args.write_policy} ({args.version})")


if __name__ == "__main__":
    main()
