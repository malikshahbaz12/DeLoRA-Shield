"""POST-HOC exploration (not the policy): round-relative peer z-score.

This rule was designed *after* looking at the first E-2 round, so it was not adopted as a policy:
adopting it would mean tuning on the test set. It is kept here so the analysis in RESULTS.md can
be reproduced.

    z_i = (peer_i - median(pairwise cos)) / (1.4826 * MAD(pairwise cos))

tau_z is calibrated on E-1 seeds 0-2 only (99th percentile + 0.02, the ADR-010 recipe) and
evaluated on E-1 held-out seeds, E-2 and E-3. Reads ground-truth labels: evaluation-side code.

Run: uv run python docs/results/posthoc_peer_z.py  (writes docs/results/posthoc_peer_z.json)
"""

from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path

import numpy as np

from delora_common.artifacts import load_artifact
from delora_common.registry import get_spec
from delora_engine.firewall.stage1_spectral import factor_matrix, peer_scores

NAMES = sorted(get_spec("distilbert").adapter_tensor_shapes(8))
OUT = Path(__file__).with_suffix(".json")


def load(rdir: str) -> tuple[list[str], np.ndarray, dict[str, str] | None]:
    ids = sorted(os.path.basename(p)[: -len(".safetensors")] for p in glob.glob(f"{rdir}/updates/*.safetensors"))
    x = factor_matrix([load_artifact(f"{rdir}/updates/{c}.safetensors")[0] for c in ids], NAMES)
    lp = rdir.rsplit("/round-000", 1)[0] + "/_labels/round-000.json"
    lab = json.loads(Path(lp).read_text())["labels"] if os.path.exists(lp) else None
    return ids, x, lab


def zscores(x: np.ndarray, m: int = 3) -> np.ndarray:
    xn = x / np.linalg.norm(x, axis=1, keepdims=True)
    c = xn @ xn.T
    pairs = c[np.triu_indices(len(c), 1)]
    med = np.median(pairs)
    mad = 1.4826 * np.median(np.abs(pairs - med))
    return np.asarray((peer_scores(c, m) - med) / mad)


def main() -> None:
    cal, hold = [], []
    for r in sorted(glob.glob("runs/e1_null/*/round-000")):
        z = zscores(load(r)[1])
        (cal if r.split("-s")[-1][0] in "012" else hold).append(z)
    calz = np.concatenate(cal)
    tau = float(np.quantile(calz, 0.99) + 0.02)
    rows = []
    for exp in ("e2_detection", "e3_noniid"):
        for r in sorted(glob.glob(f"runs/{exp}/*/round-000")):
            ids, x, lab = load(r)
            if lab is None:
                continue
            z = zscores(x)
            att = np.array([lab[c] != "honest" for c in ids])
            rows.append({
                "experiment": exp,
                "variant": r.split("/")[2],
                "attacker_z_min": round(float(z[att].min()), 3),
                "honest_z_max": round(float(z[~att].max()), 3),
                "recall": round(float(np.mean(z[att] > tau)), 3),
                "false_positives": int(np.sum(z[~att] > tau)),
                "n_honest": int((~att).sum()),
            })
    result = {
        "status": "post-hoc exploration; not adopted as policy",
        "tau_z": round(tau, 3),
        "null_cal_max": round(float(calz.max()), 3),
        "null_holdout_max": round(float(np.concatenate(hold).max()), 3) if hold else None,
        "rounds": rows,
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    main()
