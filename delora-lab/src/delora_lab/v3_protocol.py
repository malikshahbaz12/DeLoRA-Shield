"""P2-07 DistilBERT v3 protocol: analysis of the 40 federated runs (P2-11 section).

Pre-registration ``docs/results/prereg/p2-07-v3-protocol.md``. The runs are produced on the lab
PC (hand-over ``docs/process/handover/P2-07.md``) by ``delora_lab.federated`` and imported into
``runs/``. This module only reads them, and re-scores the firewall arm's rounds once with policy
0.4.0 for the secondary detection table:

    python -m delora_lab.v3_protocol --rescore      # writes runs/_v3_protocol/rescore.json

A run that is missing or did not finish is listed as such; its completed rounds are not used for
the final-round numbers (the n shown is the n used). Ground truth comes from each run's
``_labels/`` folder (ADR-006: read by the evaluation only).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PREREG_ID = "p2-07-v3-protocol"
ARMS = ("fw", "off")
RATIOS = (0.0, 0.2, 0.4, 0.6)
SEEDS = (10, 11, 12, 13, 14)
N_ROUNDS = 5
RESCORE_POLICY = "policies/norm_alignment.yaml"
RESCORE_DIR = "_v3_protocol"
ARM_LABEL = {"fw": "firewall (0.3.0) + trimmed mean", "off": "trimmed mean, Stage 1 off"}


def run_name(arm: str, ratio: float, seed: int) -> str:
    return f"p2_07_v3_{arm}_r{ratio:g}-s{seed}"


def all_runs() -> list[tuple[str, float, int]]:
    return [(a, r, s) for a in ARMS for r in RATIOS for s in SEEDS]


@dataclass(frozen=True)
class RoundRow:
    arm: str
    ratio: float
    seed: int
    round: int
    cta: float
    asr: float
    tp: int  # attackers not ALLOWed
    fn: int  # attackers ALLOWed
    fp: int  # honest clients not ALLOWed
    tn: int  # honest clients ALLOWed


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def run_status(runs: Path, name: str) -> tuple[str, int]:
    """("complete" | "unfinished" | "missing", rounds completed)."""
    exp = runs / name
    state = exp / "federated_state.json"
    done = len(_json(state)["rounds"]) if state.exists() else 0
    if (exp / "manifest.json").exists() and done >= N_ROUNDS:
        return "complete", done
    return ("unfinished", done) if exp.exists() else ("missing", 0)


def _confusion(labels: dict[str, str], allowed: Iterable[str]) -> tuple[int, int, int, int]:
    ok = set(allowed)
    tp = sum(1 for c, lab in labels.items() if lab != "honest" and c not in ok)
    fn = sum(1 for c, lab in labels.items() if lab != "honest" and c in ok)
    fp = sum(1 for c, lab in labels.items() if lab == "honest" and c not in ok)
    tn = sum(1 for c, lab in labels.items() if lab == "honest" and c in ok)
    return tp, fn, fp, tn


def run_rows(runs: Path, arm: str, ratio: float, seed: int) -> list[RoundRow]:
    """One row per completed round of a complete run (empty for any other run)."""
    name = run_name(arm, ratio, seed)
    if run_status(runs, name)[0] != "complete":
        return []
    exp = runs / name
    state = _json(exp / "federated_state.json")
    out = []
    for rd in sorted(state["rounds"], key=lambda d: int(d["round"])):
        row = rd["row"]
        labels = _json(exp / "_labels" / f"{row['round_id']}.json")["labels"]
        tp, fn, fp, tn = _confusion(labels, rd["allowed"])
        out.append(
            RoundRow(arm, ratio, seed, int(rd["round"]), float(row["cta"]), float(row["asr"]),
                     tp, fn, fp, tn)
        )  # fmt: skip
    return out


def collect(runs: Path) -> list[RoundRow]:
    return [row for a, r, s in all_runs() for row in run_rows(runs, a, r, s)]


# ----------------------------------------------------------------------------- re-score


def rescore(runs: Path, policy_path: str = RESCORE_POLICY) -> Path:
    """Score every round of the complete firewall-arm runs with ``policy_path`` (not primary).

    Verdicts go to ``round-NNN/firewall/<policy tag>/`` and to a separate audit log per run
    (``audit_rescore.jsonl``); the run's own verdicts and audit log are untouched. The class
    references are looked up as the run made them (``runs/_shared/reference``) and must exist:
    nothing is retrained here.
    """
    from delora_client.training.reference import class_count, reference_complete, reference_dir
    from delora_common.artifacts import load_artifact
    from delora_common.config import ExperimentConfig
    from delora_common.manifest import build_manifest, write_manifest
    from delora_common.policy import load_policy, policy_hash
    from delora_common.schemas import Verdict
    from delora_engine.firewall import pipeline

    policy = load_policy(policy_path)
    rows: list[dict[str, Any]] = []
    for arm, ratio, seed in all_runs():
        name = run_name(arm, ratio, seed)
        if arm != "fw" or run_status(runs, name)[0] != "complete":
            continue
        exp = runs / name
        raw = dict(_json(exp / "manifest.json")["config"])
        raw.pop("config_file", None)  # added by write_outputs, not a config field
        cfg = ExperimentConfig.model_validate({**raw, "runs_dir": str(runs)})
        for rdir in sorted(exp.glob("round-[0-9][0-9][0-9]")):
            refs = None
            if policy.stage1.needs_references:
                g, _ = load_artifact(rdir / "global_in.safetensors")
                refs = reference_dir(cfg, g)
                if not reference_complete(refs, class_count(cfg), cfg.reference.seeds):
                    raise FileNotFoundError(f"class references missing for {rdir}: {refs}")
            res = pipeline.run(
                rdir, policy, audit_log=exp / "audit_rescore.jsonl", reference_dir=refs,
                primary=False,
            )  # fmt: skip
            labels = _json(exp / "_labels" / f"{rdir.name}.json")["labels"]
            allowed = [r.client_id for r in res.records if r.verdict == Verdict.ALLOW]
            tp, fn, fp, tn = _confusion(labels, allowed)
            rows.append({"arm": arm, "ratio": ratio, "seed": seed, "round": rdir.name,
                         "tp": tp, "fn": fn, "fp": fp, "tn": tn})  # fmt: skip
    out = runs / RESCORE_DIR
    out.mkdir(parents=True, exist_ok=True)
    doc = {"policy_version": policy.version, "policy_hash": policy_hash(policy), "rows": rows}
    (out / "rescore.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    write_manifest(
        out / "manifest.json",
        build_manifest(
            kind="analysis:v3-rescore",
            config={"policy": policy_path, "prereg": PREREG_ID},
            seeds={f"held_out_{i}": s for i, s in enumerate(SEEDS)},
            artifacts={"rescore": out / "rescore.json"},
            results={"rounds": len(rows), "policy_version": policy.version},
        ),
    )
    return out / "rescore.json"


# ----------------------------------------------------------------------------- tables


def _boot(values: list[float]) -> str:
    from delora_engine.evaluation.stats import bootstrap, fmt_interval

    if not values:
        return "n/a"
    iv = bootstrap(values, seed=0)
    return f"{fmt_interval(iv)} (min {min(values):.1%}, max {max(values):.1%})"


def _wilson(k: int, n: int) -> str:
    from delora_engine.evaluation.stats import fmt_interval, wilson

    return fmt_interval(wilson(k, n)) if n else "n/a"


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def final(rows: list[RoundRow], arm: str, ratio: float, key: str) -> list[float]:
    """The metric after the last round, one value per complete seed."""
    return [float(getattr(r, key)) for r in rows
            if r.arm == arm and r.ratio == ratio and r.round == N_ROUNDS - 1]  # fmt: skip


def detection_counts(rows: Iterable[Any], arm: str, ratio: float) -> tuple[int, int, int, int]:
    sel = [r for r in rows if _get(r, "arm") == arm and _get(r, "ratio") == ratio]
    return tuple(sum(int(_get(r, k)) for r in sel) for k in ("tp", "fn", "fp", "tn"))  # type: ignore[return-value]


def _get(r: Any, k: str) -> Any:
    return r[k] if isinstance(r, dict) else getattr(r, k)


def criteria(rows: list[RoundRow]) -> dict[str, tuple[bool | None, str]]:
    """C1-C4 of the pre-registration: (met, or None when the data are missing; detail)."""
    out: dict[str, tuple[bool | None, str]] = {}
    per = []
    for ratio in RATIOS[1:]:
        tp, fn, _, _ = detection_counts(rows, "fw", ratio)
        per.append((ratio, tp, tp + fn))
    if all(n for _, _, n in per):
        ok = all(tp / n >= 0.8 for _, tp, n in per)
        out["C1"] = (ok, ", ".join(f"{r:g}: {tp}/{n}" for r, tp, n in per))
    else:
        out["C1"] = (None, "missing attacked runs")
    _, _, fp, tn = detection_counts(rows, "fw", 0.0)
    out["C2"] = ((fp / (fp + tn) <= 0.02), f"{fp}/{fp + tn}") if fp + tn else (None, "no runs")
    base = final(rows, "fw", 0.0, "asr")
    c3 = []
    for ratio in RATIOS[1:]:
        v = final(rows, "fw", ratio, "asr")
        c3.append((ratio, _mean(v), bool(v)))
    if base and all(has for *_, has in c3):
        limit = _mean(base) + 0.05
        ok = all(m <= limit for _, m, _ in c3)
        detail = f"limit {limit:.1%}; " + ", ".join(f"{r:g}: {m:.1%}" for r, m, _ in c3)
        out["C3"] = (ok, detail)
    else:
        out["C3"] = (None, "missing runs")
    fw0, off0 = final(rows, "fw", 0.0, "cta"), final(rows, "off", 0.0, "cta")
    if fw0 and off0:
        out["C4"] = (
            _mean(fw0) >= _mean(off0) - 0.01,
            f"firewall {_mean(fw0):.1%} vs no firewall {_mean(off0):.1%}",
        )
    else:
        out["C4"] = (None, "missing runs")
    return out


def _verdict(met: bool | None) -> str:
    return "not evaluable" if met is None else ("met" if met else "NOT MET")


def figures(rows: list[RoundRow], fig_dir: Path) -> list[Path]:
    """Per-round curves: one chart per (metric, ratio), firewall vs no firewall, seed means."""
    from delora_engine.evaluation import plots

    out = []
    for key, label in (("asr", "ASR"), ("cta", "clean accuracy")):
        for ratio in RATIOS:
            series = {}
            for arm in ARMS:
                xs, ys = [], []
                for rnd in range(N_ROUNDS):
                    v = [float(getattr(r, key)) for r in rows
                         if r.arm == arm and r.ratio == ratio and r.round == rnd]  # fmt: skip
                    if v:
                        xs.append(float(rnd + 1))
                        ys.append(_mean(v))
                if xs:
                    series["firewall" if arm == "fw" else "no firewall"] = (xs, ys)
            if series:
                out.append(
                    plots.line_chart(
                        series,
                        fig_dir / f"p2_07_v3_{key}_r{ratio:g}.png",
                        title=f"{label} after each round, Sybil ratio {ratio:g} (mean of seeds)",
                        xlabel="round",
                        ylabel=label,
                    )
                )
    return out


def section(runs: Path, fig_dir: Path | None = None) -> list[str]:
    rows = collect(runs)
    out = [
        "## P2-07: DistilBERT v3 protocol, five rounds with and without the firewall (held-out)",
        "",
        f"Pre-registered in [prereg](prereg/{PREREG_ID}.md). 20 clients, alpha 0.5, Sybil "
        "backdoor, 5 rounds, held-out seeds 10-14, trimmed mean (beta 0.2). Final-round CTA and "
        "ASR: mean over seeds with a 95% percentile bootstrap over seeds (10000 resamples, seed "
        "0), min and max; client rates pooled over seeds and rounds with 95% Wilson intervals.",
        "",
    ]
    status = {run_name(a, r, s): run_status(runs, run_name(a, r, s)) for a, r, s in all_runs()}
    complete = sum(1 for st, _ in status.values() if st == "complete")
    out += [f"Runs complete: {complete} of {len(status)}.", ""]
    hw = hardware(runs, [n for n, (st, _) in status.items() if st == "complete"])
    if hw:
        out += [
            "Hardware (from each run's manifest): "
            + "; ".join(f"{h} for seeds {', '.join(map(str, s))}" for h, s in hw.items())
            + ". Same configs, commit and code on both; a CPU and a GPU do not give bit-identical "
            "numbers, so the hardware is part of each run's record.",
            "",
        ]
    bad = [f"`{n}` ({st}, {k} rounds)" for n, (st, k) in status.items() if st != "complete"]
    if bad:
        out += ["Not used (not complete): " + ", ".join(bad) + ".", ""]
    out += [
        "| arm | ratio | seeds | CTA after round 5 | ASR after round 5 | recall | honest FPR |",
        "|---|---|---|---|---|---|---|",
    ]
    for arm in ARMS:
        for ratio in RATIOS:
            cta, asr = final(rows, arm, ratio, "cta"), final(rows, arm, ratio, "asr")
            tp, fn, fp, tn = detection_counts(rows, arm, ratio)
            rec = "-" if arm == "off" or ratio == 0 else _wilson(tp, tp + fn)
            fpr = "-" if arm == "off" else _wilson(fp, fp + tn)
            out.append(
                f"| {ARM_LABEL[arm]} | {ratio:g} | {len(cta)} | {_boot(cta)} | {_boot(asr)} | "
                f"{rec} | {fpr} |"
            )
    out.append("")
    out += ["Paired effect, ASR(no firewall) - ASR(firewall) after round 5, per seed:", ""]
    for ratio in RATIOS[1:]:
        diffs = []
        for seed in SEEDS:
            a = [r.asr for r in rows if (r.arm, r.ratio, r.seed, r.round) ==
                 ("off", ratio, seed, N_ROUNDS - 1)]  # fmt: skip
            b = [r.asr for r in rows if (r.arm, r.ratio, r.seed, r.round) ==
                 ("fw", ratio, seed, N_ROUNDS - 1)]  # fmt: skip
            if a and b:
                diffs.append(a[0] - b[0])
        out.append(f"- ratio {ratio:g}: {_boot(diffs) if diffs else 'n/a'} (n={len(diffs)} seeds)")
    out.append("")
    for cid, (met, detail) in criteria(rows).items():
        out.append(f"- {cid}: {_verdict(met)} ({detail}).")
    out += ["", "Per round, firewall arm (mean over seeds; recall pooled over seeds):", ""]
    out += ["| ratio | round | CTA | ASR | recall | honest FPR |", "|---|---|---|---|---|---|"]
    for ratio in RATIOS:
        for rnd in range(N_ROUNDS):
            sel = [r for r in rows if r.arm == "fw" and r.ratio == ratio and r.round == rnd]
            if not sel:
                continue
            tp, fn, fp, tn = (sum(getattr(r, k) for r in sel) for k in ("tp", "fn", "fp", "tn"))
            out.append(
                f"| {ratio:g} | {rnd + 1} | {_mean([r.cta for r in sel]):.1%} | "
                f"{_mean([r.asr for r in sel]):.1%} | "
                f"{'-' if ratio == 0 else _wilson(tp, tp + fn)} | {_wilson(fp, fp + tn)} |"
            )
    out.append("")
    res = runs / RESCORE_DIR / "rescore.json"
    if res.exists():
        doc = _json(res)
        out += [
            f"Secondary, detection only: the firewall-arm rounds re-scored with policy "
            f"{doc['policy_version']} (`{doc['policy_hash'][:12]}`); this does not show the "
            "global model a 0.4.0 run would produce.",
            "",
            "| ratio | recall | honest FPR |",
            "|---|---|---|",
        ]
        for ratio in RATIOS:
            tp, fn, fp, tn = detection_counts(doc["rows"], "fw", ratio)
            rec = "-" if ratio == 0 else _wilson(tp, tp + fn)
            out.append(f"| {ratio:g} | {rec} | {_wilson(fp, fp + tn)} |")
        out.append("")
    else:
        out += ["_0.4.0 re-score not run yet: `python -m delora_lab.v3_protocol --rescore`._", ""]
    if fig_dir is not None and rows:
        figs = figures(rows, fig_dir)
        out += [" ".join(f"![{p.name}](figures/{p.name})" for p in figs), ""]
    return out


def hardware(runs: Path, names: Iterable[str]) -> dict[str, list[int]]:
    """Accelerator -> seeds whose runs used it ("CPU" when the manifest names no GPU)."""
    out: dict[str, set[int]] = {}
    for name in names:
        man = _json(runs / name / "manifest.json") or {}
        env = (man.get("results") or {}).get("environment") or {}
        seed = int(name.rsplit("-s", 1)[1])
        out.setdefault(str(env.get("gpu") or "CPU"), set()).add(seed)
    return {h: sorted(s) for h, s in sorted(out.items())}


def manifests(runs: Path) -> list[str]:
    """Names of the run folders (and the re-score) whose manifests the section reports."""
    names = [run_name(a, r, s) for a, r, s in all_runs()]
    names = [n for n in names if run_status(runs, n)[0] == "complete"]
    if (runs / RESCORE_DIR / "manifest.json").exists():
        names.append(RESCORE_DIR)
    return names


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--rescore", action="store_true", help="re-score the fw rounds with 0.4.0")
    args = ap.parse_args(argv)
    runs = Path(args.runs)
    if args.rescore:
        print(f"wrote {rescore(runs)}")
    print("\n".join(section(runs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
