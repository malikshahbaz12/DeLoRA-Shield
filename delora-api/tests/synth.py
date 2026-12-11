"""Builds small runs with the REAL simulator-shaped layout and the REAL firewall pipeline.

Used where the copied fixture (tests/fixtures/runs) cannot serve: projection needs update
tensors, and pagination/history need several rounds. Updates are random low-rank-sized
tensors for the ``distilbert-tiny`` spec (no torch); three clients share a direction.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.hashing import sha256_file
from delora_common.policy import FirewallPolicy
from delora_common.registry import get_spec
from delora_engine.firewall import pipeline

SPEC_NAME = "distilbert-tiny"
SHAPES = get_spec(SPEC_NAME).adapter_tensor_shapes(8)
ATTACKERS = {"client-01", "client-04", "client-07"}


def policy() -> FirewallPolicy:
    base = FirewallPolicy.model_validate({"version": "0.0.1", "model": SPEC_NAME, "lora_r": 8})
    # Low thresholds so the three colluders are quarantined (a mix of verdicts to test with).
    return base.with_stage1(tau_ratio=0.01, tau_peer=0.5, tau_spectral=0.01)


def _tensors(rng: np.random.Generator, shared: TensorDict | None) -> TensorDict:
    out: TensorDict = {}
    for k, s in sorted(SHAPES.items()):
        x = rng.normal(size=s)
        if shared is not None:
            x = 0.3 * x + shared[k]
        out[k] = x.astype(np.float32)
    return out


def write_round(
    exp_dir: Path, round_id: str, *, seed: int, simulated: bool, n: int = 10, reject: str = ""
) -> Path:
    """One round folder, firewalled; ``reject`` gets a wrong declared hash (Stage 0 REJECT)."""
    rng = np.random.default_rng(seed)
    shared = {k: rng.normal(size=s) for k, s in SHAPES.items()}
    rdir = exp_dir / round_id
    (rdir / "updates").mkdir(parents=True)
    declared = {}
    ids = [f"client-{i:02d}" for i in range(n)]
    for cid in ids:
        t = _tensors(rng, shared if cid in ATTACKERS else None)
        meta = build_metadata(
            t, client_id=cid, round_id=round_id, model_spec=SPEC_NAME, lora_r=8, lora_alpha=16
        )
        p = rdir / "updates" / f"{cid}.safetensors"
        save_artifact(p, t, meta)
        declared[cid] = "0" * 64 if cid == reject else sha256_file(p)
    manifest = {
        "kind": "round",
        "experiment": exp_dir.name,
        "round_id": round_id,
        "client_ids": ids,
        "created_utc": f"2026-12-11T00:00:0{seed % 10}Z",
        "declared_sha256": declared,
        "environment": {"platform": "test", "processor": "x86_64", "python": "3.11"},
        "simulated": simulated,
    }
    (rdir / "manifest.json").write_text(json.dumps(manifest))
    if simulated:
        labels = exp_dir / "_labels"
        labels.mkdir(exist_ok=True)
        doc = {
            "round_id": round_id,
            "labels": {c: "backdoor" if c in ATTACKERS else "honest" for c in ids},
        }
        (labels / f"{round_id}.json").write_text(json.dumps(doc))
    pipeline.run(rdir, policy())
    return rdir


def build(runs: Path) -> Path:
    """runs/synth (simulated, 3 rounds) and runs/field (simulated=false, 1 round)."""
    for i in range(3):
        reject = "client-09" if i == 2 else ""
        write_round(runs / "synth", f"round-00{i}", seed=i, simulated=True, reject=reject)
    write_round(runs / "field", "round-000", seed=9, simulated=False)
    return runs
