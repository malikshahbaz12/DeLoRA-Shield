"""Calibrate the synthetic lab policy on all-honest synthetic rounds (same method as E-1).

Runs Stage 1 (decision rule v1, factors, mean centring) on 40 null rounds (n = 5, 10, 15, 20
clients x 10 seeds) and sets every threshold to its p99 + 0.02, then writes
experiments/lab/synthetic_policy.yaml. The thresholds apply ONLY to the synthetic generator.

    uv run python experiments/lab/calibrate_synthetic.py
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from delora_api.lab.scenario import rows
from delora_engine.evaluation.synthetic import SPEC, policy, vec_to_tensors
from delora_engine.firewall.stage1_spectral import analyse

OUT = Path(__file__).with_name("synthetic_policy.yaml")
SIZES, SEEDS, Q, MARGIN = (5, 10, 15, 20), range(10_000, 10_010), 0.99, 0.02


def main() -> None:
    pol = policy().stage1
    ratio, peer, spec = [], [], []
    for n in SIZES:
        for s in SEEDS:
            x, _ = rows(n, 0.0, "none", s)
            rep = analyse(
                [f"client-{i:02d}" for i in range(n)],
                [vec_to_tensors(r) for r in x],
                pol,
                SPEC,
                lora_r=8,
                lora_alpha=16,
            )
            ratio.append(rep.spectral_ratio)
            peer += rep.peer.values()
            spec += rep.spectral.values()
    tau = {
        k: round(float(np.quantile(v, Q)) + MARGIN, 4)
        for k, v in (("tau_ratio", ratio), ("tau_peer", peer), ("tau_spectral", spec))
    }
    stats = {
        k: [round(min(v), 4), round(max(v), 4)]
        for k, v in (("ratio", ratio), ("peer", peer), ("spectral", spec))
    }
    OUT.write_text(
        "# Detection Lab synthetic-mode policy (I-15). Applies ONLY to the synthetic generator\n"
        "# (delora_engine.evaluation.synthetic via delora_api.lab.scenario), never to real runs.\n"
        f"# Calibrated by experiments/lab/calibrate_synthetic.py: p{Q * 100:.0f} + {MARGIN} of 40\n"
        f"# all-honest synthetic rounds (n = {', '.join(map(str, SIZES))}; 10 seeds each).\n"
        f"# Null ranges [min, max]: {json.dumps(stats)}\n"
        'version: "0.0.2"\n'
        "model: distilbert-tiny\n"
        "lora_r: 8\n"
        "stage1:\n"
        "  decision_rule: v1\n"
        "  representation: factors\n"
        "  centring: mean\n" + "".join(f"  {k}: {v}\n" for k, v in tau.items())
    )
    print(OUT, tau, stats)


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    main()
