"""Score attack attribution on scored experiments (P2-05, ADR-017).

    python -m delora_lab.attribution_eval --experiments p2_05_attr_backdoor p2_05_attr_untargeted

For every result row of the named experiments (one per variant and engine), the latest audit
records of that run tag are paired with the simulator's labels of the round it scored (the
``rounds_from`` experiment's ``_labels``) and summarised by
``delora_engine.evaluation.attribution.evaluate_attribution``: pooled, and per attack and ratio.
Development seeds are refused, so this tool cannot be pointed at the rounds the rules were fitted
on. Writes ``runs/_attribution_eval/heldout_eval.json`` and its manifest (the report's guard checks
it against the frozen pre-registration ``p2-05-attribution``).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import time
from pathlib import Path
from typing import Any

from delora_common.manifest import build_manifest, write_manifest

DEVELOPMENT_SEEDS = frozenset({0, 1, 2})  # P2-04 fit seeds


def _jsonable(x: Any) -> Any:
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return _jsonable(dataclasses.asdict(x))
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_jsonable(v) for v in x]
    if isinstance(x, float) and math.isnan(x):
        return None
    return x


def experiment_outcomes(
    exp_dir: Path,
) -> list[tuple[dict[str, Any], list[Any], dict[tuple[str, str], dict[str, list[str]]]]]:
    """(result row, outcomes, true groups) per result row of one scored experiment."""
    from delora_engine.evaluation.attribution import outcomes_of_round, true_groups
    from delora_engine.evaluation.detection import latest_records, load_labels

    rows = json.loads((exp_dir / "results.json").read_text())
    audit = exp_dir / "audit.jsonl"
    out = []
    for r in sorted(rows, key=lambda r: (r["variant"], r["engine"])):
        if int(r["seed"]) in DEVELOPMENT_SEEDS:
            raise ValueError(f"{exp_dir.name}/{r['variant']}: seed {r['seed']} is a fit seed")
        sim_dir = Path(r["round_dir"]).parent
        labels = load_labels(sim_dir)
        recs = latest_records(audit, run_tag=f"{r['variant']}|{r['engine']}")
        key = f"{r['variant']}|{r['engine']}"
        outs: list[Any] = []
        groups: dict[tuple[str, str], dict[str, list[str]]] = {}
        for rid in sorted(recs):
            lab = labels[rid]["labels"]
            outs += outcomes_of_round(key, rid, lab, recs[rid])
            groups[(key, rid)] = true_groups(lab)
        out.append((r, outs, groups))
    return out


def main(argv: list[str] | None = None) -> None:
    from delora_engine.evaluation.attribution import evaluate_attribution

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    ap.add_argument(
        "--experiments", nargs="+", default=["p2_05_attr_backdoor", "p2_05_attr_untargeted"]
    )
    ap.add_argument("--out", type=Path, default=Path("runs/_attribution_eval/heldout_eval.json"))
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    pooled: list[Any] = []
    pooled_groups: dict[tuple[str, str], dict[str, list[str]]] = {}
    by_cell: dict[str, tuple[list[Any], dict[tuple[str, str], dict[str, list[str]]]]] = {}
    policies: set[tuple[str, str]] = set()
    for exp in args.experiments:
        for row, outs, groups in experiment_outcomes(args.runs_dir / exp):
            policies.add((str(row["policy_version"]), str(row["policy_hash"])))
            pooled += outs
            pooled_groups.update(groups)
            cell = by_cell.setdefault(f"{row['attack']}-r{row['ratio']}", ([], {}))
            cell[0].extend(outs)
            cell[1].update(groups)
    res = {
        "experiments": args.experiments,
        "policies": sorted(policies),
        "pooled": evaluate_attribution(pooled, pooled_groups),
        "cells": {k: evaluate_attribution(o, g) for k, (o, g) in sorted(by_cell.items())},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(_jsonable(res), indent=2) + "\n", "utf-8")
    write_manifest(
        args.out.parent / "manifest.json",
        build_manifest(
            kind="analysis:attribution_heldout",
            config={"experiments": args.experiments},
            seeds={},
            artifacts={"results": args.out},
            timing={"wall": time.perf_counter() - t0},
            results={"policies": sorted(policies), "n_client_rounds": len(pooled)},
        ),
    )
    print(json.dumps(_jsonable(res["pooled"]), indent=2))


if __name__ == "__main__":
    main()
