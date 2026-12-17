"""Factor-averaging audit (P2-09, ADR-015).

    python -m delora_lab.aggregation_audit --experiments e1_null smoke_llama_tiny

For every round folder of the named experiments, the honest clients' updates (simulator labels)
are compared against the round's global adapter with
``delora_engine.aggregation.factor_averaging_error``: the relative Frobenius error of the product
of mean factors against the mean of the products, per layer and overall, both relative to the mean
product and relative to the change the round makes. Writes
``runs/_audit/factor_averaging.json`` and its manifest. A measurement, not a pre-registered
comparison: nothing is fitted or chosen from it.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from delora_common.artifacts import load_artifact
from delora_common.manifest import build_manifest, write_manifest


def round_dirs(exp_dir: Path) -> list[Path]:
    """Round folders with labels: <exp>/round-NNN or <exp>/<variant>/round-NNN."""
    out = []
    for rd in sorted(exp_dir.glob("round-*")) + sorted(exp_dir.glob("*/round-*")):
        if (rd / "global_in.safetensors").is_file() and (rd.parent / "_labels").is_dir():
            out.append(rd)
    return out


def audit_round(rd: Path) -> dict[str, Any]:
    from delora_engine.aggregation import factor_averaging_error

    labels = json.loads((rd.parent / "_labels" / f"{rd.name}.json").read_text())["labels"]
    g, meta = load_artifact(rd / "global_in.safetensors")
    ups = []
    for p in sorted((rd / "updates").glob("*.safetensors")):
        t, m = load_artifact(p)
        if labels.get(m.client_id) == "honest":
            ups.append(t)
    res = factor_averaging_error(ups, g)
    layers = res.pop("layers")
    worst = max(layers.items(), key=lambda kv: kv[1]["rel_to_mean_product"])
    return {
        "round": str(rd),
        "model": meta.model_spec,
        "n_honest": len(ups),
        **res,
        "worst_layer": worst[0],
        "worst_layer_rel_to_mean_product": worst[1]["rel_to_mean_product"],
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from delora_engine.evaluation.stats import bootstrap

    out: dict[str, Any] = {}
    for key in ("rel_to_mean_product", "rel_to_mean_change"):
        vals = [float(r[key]) for r in rows]
        iv = bootstrap(vals)
        out[key] = {
            "mean": iv.estimate,
            "ci95": [iv.low, iv.high],
            "min": float(np.min(vals)),
            "max": float(np.max(vals)),
        }
    out["rounds"] = len(rows)
    out["honest_clients_per_round"] = sorted({int(r["n_honest"]) for r in rows})
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    ap.add_argument("--experiments", nargs="+", default=["e1_null", "smoke_llama_tiny"])
    ap.add_argument("--out", type=Path, default=Path("runs/_audit/factor_averaging.json"))
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    res: dict[str, Any] = {"experiments": {}}
    for exp in args.experiments:
        rows = [audit_round(rd) for rd in round_dirs(args.runs_dir / exp)]
        if not rows:
            raise SystemExit(f"{exp}: no round folders with labels")
        res["experiments"][exp] = {"summary": summarise(rows), "rounds": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    write_manifest(
        args.out.parent / "manifest.json",
        build_manifest(
            kind="audit:factor_averaging",
            config={"experiments": args.experiments, "runs_dir": str(args.runs_dir)},
            seeds={},
            artifacts={"results": args.out},
            timing={"wall": time.perf_counter() - t0},
            results={e: v["summary"] for e, v in res["experiments"].items()},
        ),
    )
    print(json.dumps({e: v["summary"] for e, v in res["experiments"].items()}, indent=2))


if __name__ == "__main__":
    main()
