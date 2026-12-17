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
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np


def calibrate(
    rows: list[dict[str, Any]], seeds: list[int], *, q: float = 0.99, margin: float = 0.02
) -> dict[str, Any]:
    """Compute thresholds from detection rows of an all-honest experiment."""
    ratios: list[float] = []
    peer: list[float] = []
    spectral: list[float] = []
    mp: list[float] = []
    proj: list[float] = []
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
    }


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
    args = ap.parse_args(argv)
    if args.federated_run is not None:
        exp = args.federated_run
        rows, seed = federated_rows(exp)
        res = calibrate(rows, [seed], q=args.q, margin=args.margin)
        res["source_run"] = exp.name
    else:
        exp = Path(args.runs_dir) / args.experiment
        rows = json.loads((exp / "results.json").read_text())
        res = calibrate(rows, args.seeds, q=args.q, margin=args.margin)
    (exp / "calibration.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
