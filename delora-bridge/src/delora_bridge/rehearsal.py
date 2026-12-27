"""A rehearsal: a run in which the firewall Blocks attackers, so that a slash can be seen (P5-13).

No policy in use can Block today. That needs Stage 2, and its values are fitted on trained rounds
(P3-05). This module makes rounds of GENERATED updates and has the real firewall judge them with a
policy of their own, ``experiments/lab/rehearsal_policy.yaml``, whose thresholds hold for this
generator and nothing else. Every file says so: the run is marked as simulated and synthetic, and
the console shows it with that label. It measures nothing about the firewall.

The generator is the model of ADR-012 and ADR-019: an update is the direction of its client's
largest class plus noise, and the members of a ring also share one more direction, round after
round. One honest client sends another file than it declared, so that a missing reveal is seen too.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np

from delora_api.service import MERGE_RECORD
from delora_api.studio.compare import trimmed_beta
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.hashing import sha256_bytes
from delora_common.manifest import environment
from delora_common.policy import FirewallPolicy
from delora_common.synthetic import DIM, SPEC_NAME, vec_to_tensors, write_named_round
from delora_engine.aggregation import get_aggregator
from delora_engine.firewall import pipeline

POLICY = Path("experiments/lab/rehearsal_policy.yaml")
EXPERIMENT = "lab"
CLASSES = 4
RING = "sybil_ring"
GENERATOR = "delora_bridge.rehearsal"
_BASIS = np.linalg.qr(np.random.default_rng(100).normal(size=(DIM, CLASSES + 1)))[0].T
CLASS_DIRECTION, RING_DIRECTION = _BASIS[:CLASSES], _BASIS[CLASSES]


def client_names(clients: int) -> list[str]:
    return [f"client-{i:02d}" for i in range(clients)]


def ring_of(clients: int, attackers: int, seed: int) -> list[str]:
    """Which clients are the attackers of a run."""
    chosen = np.random.default_rng([seed, 1]).permutation(clients)[:attackers]
    return sorted(client_names(clients)[i] for i in chosen)


def updates(clients: int, ring: list[str], seed: int, round_no: int) -> dict[str, np.ndarray]:
    """One round: a client keeps its class for the whole run, and its noise is new every round."""
    classes = np.random.default_rng([seed, 2]).integers(0, CLASSES, size=clients)
    noise = np.random.default_rng([seed, 3, round_no]).normal(size=(clients, DIM)) / np.sqrt(DIM)
    return {
        name: CLASS_DIRECTION[classes[i]] + noise[i] + (0.8 * RING_DIRECTION if name in ring else 0)
        for i, name in enumerate(client_names(clients))
    }


def write_references(folder: Path) -> Path:
    """The coordinator's class references, which decision rule v2 projects out."""
    rng = np.random.default_rng(7)
    folder.mkdir(parents=True, exist_ok=True)
    for c in range(CLASSES):
        for k in range(2):
            t = vec_to_tensors(CLASS_DIRECTION[c] + 0.5 * rng.normal(size=DIM) / np.sqrt(DIM))
            _save(folder / f"class-{c}-s{k}.safetensors", t, "coordinator_reference", f"class-{c}")
    return folder


def _save(path: Path, t: TensorDict, kind: Any, round_id: str) -> None:
    meta = build_metadata(
        t,
        client_id="coordinator",
        round_id=round_id,
        model_spec=SPEC_NAME,
        lora_r=8,
        lora_alpha=16,
        kind=kind,
    )
    save_artifact(path, t, meta)


def _merge(folder: Path, allowed: list[str]) -> TensorDict | None:
    """The trimmed mean of what the firewall let through, as in a live run."""
    start, _ = load_artifact(folder / "global_in.safetensors")
    made: TensorDict | None = None
    beta = trimmed_beta()
    names = {p.stem for p in (folder / "updates").iterdir()}
    if allowed:
        parts = [load_artifact(folder / "updates" / f"{c}.safetensors")[0] for c in allowed]
        mean = get_aggregator("trimmed_mean", beta=beta)(parts, None)
        made = {k: (start[k] + mean[k]).astype(np.float32) for k in start}
        _save(folder / "global_out.safetensors", made, "global_adapter", folder.name)
    record = {
        "method": f"trimmed_mean (engine aggregator, beta {beta})",
        "included": allowed,
        "excluded": sorted(names - set(allowed)),
        "saved": made is not None,
    }
    (folder / MERGE_RECORD).write_text(json.dumps(record, indent=1), encoding="utf-8")
    return made


def make_run(
    runs: Path,
    policy: FirewallPolicy,
    *,
    rounds: int = 3,
    clients: int = 10,
    attackers: int = 4,
    seed: int = 0,
    name: str | None = None,
) -> str:
    """Write a run and have it judged. Returns its id."""
    folder = runs / EXPERIMENT / (name or time.strftime("rehearsal-%Y%m%dT%H%M%SZ", time.gmtime()))
    if folder.exists():
        raise FileExistsError(f"{folder} exists already")
    ring = ring_of(clients, attackers, seed)
    honest = [c for c in client_names(clients) if c not in ring]
    references = write_references(folder / "_reference")
    model: TensorDict | None = None
    for r in range(rounds):
        round_id = f"round-{r:03d}"
        rows = updates(clients, ring, seed, r)
        rdir = write_named_round(folder, rows, round_id=round_id, global_in=model)
        manifest_file = rdir / "manifest.json"
        declared = json.loads(manifest_file.read_text(encoding="utf-8"))["declared_sha256"]
        if r == 1:
            declared[honest[0]] = sha256_bytes(b"another file than the one that was sent")
        manifest = {
            "kind": "round",
            "experiment": EXPERIMENT,
            "round_id": round_id,
            "client_ids": sorted(rows),
            "declared_sha256": declared,
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "environment": environment(),
            "lab": True,
            "mode": "synthetic",
            "simulated": True,
            "generator": GENERATOR,
            "seed": seed,
        }
        manifest_file.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
        labels = folder / "_labels"
        labels.mkdir(exist_ok=True)
        truth = {c: RING if c in ring else "honest" for c in sorted(rows)}
        (labels / f"{round_id}.json").write_text(
            json.dumps({"round_id": round_id, "labels": truth}, indent=1), encoding="utf-8"
        )
        # with the round, so that validators judge it with the same ones (ADR-026)
        shutil.copytree(references, rdir / "reference", dirs_exist_ok=True)
        result = pipeline.run(
            rdir,
            policy,
            reference_dir=references,
            stage2_root=folder / "_stage2" if policy.stage2 is not None else None,
            primary=True,
        )
        model = _merge(rdir, sorted(result.allowed())) or model
    return f"{EXPERIMENT}--{folder.name}"
