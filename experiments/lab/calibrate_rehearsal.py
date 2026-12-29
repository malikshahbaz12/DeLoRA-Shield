"""Set the thresholds of the rehearsal policy on generated rounds (P5-13).

``tau_projected_peer`` is the p99 + 0.02 of 40 all-honest rounds (n = 5, 10, 15, 20 clients x 10
seeds), as for the synthetic lab policy. ``tau_persist`` lies in the middle between the most
persistent honest client and the least persistent ring member of 10 runs of 4 rounds. Both hold for
the generator of ``delora_bridge.rehearsal`` ONLY and say nothing about trained updates: the
Stage 2 values of the real policy come from P3-05.

    uv run python experiments/lab/calibrate_rehearsal.py
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from delora_bridge import rehearsal
from delora_common.policy import FirewallPolicy

OUT = Path(__file__).with_name("rehearsal_policy.yaml")
SIZES, SEEDS, Q, MARGIN = (5, 10, 15, 20), range(10_000, 10_010), 0.99, 0.02
BETA, K = 0.5, 2


def _policy(tau_projected_peer: float, tau_persist: float) -> FirewallPolicy:
    return FirewallPolicy.model_validate(
        {
            "version": "0.0.3",
            "model": rehearsal.SPEC_NAME,
            "lora_r": 8,
            "stage1": {
                "decision_rule": "v2",
                "representation": "factors",
                "centring": "none",
                "tau_projected_peer": tau_projected_peer,
            },
            "stage2": {
                "beta": BETA,
                "k": K,
                "tau_persist": tau_persist,
                "fitted_on": "generated updates (experiments/lab/calibrate_rehearsal.py)",
            },
        }
    )


def _scores(folder: Path, score: str) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for line in (folder / "audit.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if score in (rec.get("scores") or {}):
            out.setdefault(rec["client_id"], []).append(float(rec["scores"][score]))
    return out


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp)
        never = _policy(1.0, 1.0)
        peer: list[float] = []
        for n in SIZES:
            for seed in SEEDS:
                name = f"honest-{n}-{seed}"
                rehearsal.make_run(
                    runs, never, rounds=1, clients=n, attackers=0, seed=seed, name=name
                )
                for values in _scores(runs / "lab" / name, "projected_peer").values():
                    peer += values
        tau_peer = round(float(np.quantile(peer, Q)) + MARGIN, 4)
        honest: list[float] = []
        ring: list[float] = []
        for seed in SEEDS:
            name = f"ring-{seed}"
            rehearsal.make_run(runs, _policy(tau_peer, 1.0), rounds=4, seed=seed, name=name)
            members = rehearsal.ring_of(10, 4, seed)
            for client, values in _scores(runs / "lab" / name, "persistence").items():
                (ring if client in members else honest).extend(values[1:])
    tau_persist = round((max(honest) + min(ring)) / 2, 2)
    stats = {
        "honest_projected_peer": [round(min(peer), 4), round(max(peer), 4)],
        "honest_persistence": [round(min(honest), 4), round(max(honest), 4)],
        "ring_persistence": [round(min(ring), 4), round(max(ring), 4)],
    }
    assert max(honest) < tau_persist < min(ring), stats
    OUT.write_text(
        "# Policy of the bridge's rehearsal (`delora-bridge rehearse`, P5-13). It applies ONLY to\n"
        "# the generated updates of delora_bridge.rehearsal, never to a trained round, and its\n"
        "# Stage 2 values say nothing about the real ones (P3-05).\n"
        "# Made by experiments/lab/calibrate_rehearsal.py.\n"
        f"# Ranges [min, max]: {json.dumps(stats)}\n"
        'version: "0.0.3"\n'
        f"model: {rehearsal.SPEC_NAME}\n"
        "lora_r: 8\n"
        "stage1:\n"
        "  decision_rule: v2\n"
        "  representation: factors\n"
        "  centring: none\n"
        f"  tau_projected_peer: {tau_peer}\n"
        "stage2:\n"
        f"  beta: {BETA}\n"
        f"  k: {K}\n"
        f"  tau_persist: {tau_persist}\n"
        "  fitted_on: generated updates (experiments/lab/calibrate_rehearsal.py)\n",
        encoding="utf-8",
    )
    print(OUT, stats)


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    main()
