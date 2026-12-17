"""Score ablation from stored Stage 1 reports (P2-10, prereg p2-10-ablation).

    python -m delora_lab.ablation

Each Stage 1 score is a detector of its own with its null-calibrated threshold from the scoring
policy (``policies/norm_alignment.yaml`` 0.4.0; every threshold is the E-1 null 99th percentile
+ 0.02, or 1st percentile - 0.02 for the alignments):

    peer > tau_peer, spectral > tau_spectral, projected_peer > tau_projected_peer,
    norm_z > tau_norm_z, align_reference < tau_align_reference, align_cohort < tau_align_cohort.

``all_scores`` flags a client when any of them fires; ``without_<score>`` drops one; ``only_<score>``
keeps one. The union is an analysis device, not a shipped policy: the shipped rules are reported
beside it (``rule_v1``: round spike ratio AND peer AND spectral, ADR-010; ``policy_0.3.0``:
projected peer, ADR-012; ``policy_0.4.0``: projected peer OR norm OR either alignment, ADR-021).
Recall and false-positive rate are pooled over seeds per attack and ratio, with Wilson 95%
intervals. Reads reports written with the 0.4.0 policy only; ground truth from the simulator
labels. Writes ``runs/_ablation/ablation.json`` and its manifest.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from delora_common.manifest import build_manifest, write_manifest

Report = dict[str, Any]
Cond = Callable[[Report, str], bool]

SCORES: dict[str, Cond] = {
    "peer": lambda r, c: r["peer"][c] > r["thresholds"]["tau_peer"],
    "spectral": lambda r, c: r["spectral"][c] > r["thresholds"]["tau_spectral"],
    "projected_peer": lambda r, c: r["projected_peer"][c] > r["thresholds"]["tau_projected_peer"],
    "norm_bound": lambda r, c: r["norm_z"][c] > r["thresholds"]["tau_norm_z"],
    "ref_alignment": lambda r, c: r["align_reference"][c] < r["thresholds"]["tau_align_reference"],
    "cohort_alignment": lambda r, c: r["align_cohort"][c] < r["thresholds"]["tau_align_cohort"],
}
POLICY_VERSION = "0.4.0"


def _union(names: list[str]) -> Cond:
    return lambda r, c: any(SCORES[n](r, c) for n in names)


def detectors() -> dict[str, Cond]:
    names = list(SCORES)
    out: dict[str, Cond] = {"all_scores": _union(names)}
    for n in names:
        out[f"without_{n}"] = _union([m for m in names if m != n])
    for n in names:
        out[f"only_{n}"] = _union([n])
    out["rule_v1"] = lambda r, c: (
        r["spectral_ratio"] > r["thresholds"]["tau_ratio"]
        and r["peer"][c] > r["thresholds"]["tau_peer"]
        and r["spectral"][c] > r["thresholds"]["tau_spectral"]
    )
    out["policy_0.3.0"] = _union(["projected_peer"])
    out["policy_0.4.0"] = _union(
        ["projected_peer", "norm_bound", "ref_alignment", "cohort_alignment"]
    )
    return out


def scored_rounds(exp_dir: Path) -> list[tuple[dict[str, Any], Report, dict[str, str]]]:
    """(result row, Stage 1 report, labels) for every 0.4.0-scored round of an experiment."""
    rows = json.loads((exp_dir / "results.json").read_text())
    out = []
    for row in sorted(rows, key=lambda r: r["variant"]):
        if row["policy_version"] != POLICY_VERSION:
            continue
        rep = json.loads((Path(row["report_dir"]) / "stage1_report.json").read_text())
        sim = Path(row["round_dir"]).parent
        labels = json.loads((sim / "_labels" / "round-000.json").read_text())["labels"]
        out.append((row, rep, labels))
    if not out:
        raise ValueError(f"{exp_dir.name}: no rounds scored with policy {POLICY_VERSION}")
    return out


def ablate(rounds: list[tuple[dict[str, Any], Report, dict[str, str]]]) -> dict[str, Any]:
    """Counts and Wilson intervals per (attack, ratio) cell and detector."""
    from delora_engine.evaluation.stats import wilson

    cells: dict[str, dict[str, dict[str, int]]] = {}
    seeds: dict[str, set[int]] = {}
    for row, rep, labels in rounds:
        key = f"{row['attack']}-r{row['ratio']}"
        seeds.setdefault(key, set()).add(int(row["seed"]))
        for name, cond in detectors().items():
            c = cells.setdefault(key, {}).setdefault(name, {"tp": 0, "fn": 0, "fp": 0, "tn": 0})
            for cid in rep["client_ids"]:
                flag = cond(rep, cid)
                if labels[cid] == "honest":
                    c["fp" if flag else "tn"] += 1
                else:
                    c["tp" if flag else "fn"] += 1
    out: dict[str, Any] = {}
    for key, by_det in sorted(cells.items()):
        out[key] = {"seeds": sorted(seeds[key]), "detectors": {}}
        for name, c in by_det.items():
            out[key]["detectors"][name] = {
                **c,
                "recall": dataclasses.asdict(wilson(c["tp"], c["tp"] + c["fn"])),
                "fpr": dataclasses.asdict(wilson(c["fp"], c["fp"] + c["tn"])),
            }
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    ap.add_argument(
        "--experiments",
        nargs="+",
        default=["p2_10_ablation_e2h", "p2_03_heldout", "p2_03_null_e1", "p2_03_null_e1h"],
    )
    ap.add_argument("--out", type=Path, default=Path("runs/_ablation/ablation.json"))
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    res = {e: ablate(scored_rounds(args.runs_dir / e)) for e in args.experiments}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    write_manifest(
        args.out.parent / "manifest.json",
        build_manifest(
            kind="analysis:ablation",
            config={"experiments": args.experiments, "policy_version": POLICY_VERSION},
            seeds={},
            artifacts={"results": args.out},
            timing={"wall": time.perf_counter() - t0},
            results={"cells": {e: sorted(v) for e, v in res.items()}},
        ),
    )
    print(json.dumps({e: sorted(v) for e, v in res.items()}, indent=2))


if __name__ == "__main__":
    main()
