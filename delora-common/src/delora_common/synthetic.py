"""Synthetic round generator (DR-002 testbed): the I-11 test builders (I-15), moved UNCHANGED
from ``delora_engine.evaluation.synthetic`` into delora_common (I-28) so that the client's
roster simulator can use them without depending on the engine. The engine module re-exports
everything here, so its callers and outputs are unchanged.

No torch, no downloads. Rows live in the ``distilbert-tiny`` factor space; ``write_round`` turns
them into a round folder with declared hashes that the real firewall pipeline accepts.
``write_named_round`` (I-28, additive) does the same for rows keyed by arbitrary node ids.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.hashing import sha256_file
from delora_common.registry import get_spec

SPEC_NAME = "distilbert-tiny"
SPEC = get_spec(SPEC_NAME)
NAMES = sorted(SPEC.adapter_tensor_shapes(8))
SHAPES = SPEC.adapter_tensor_shapes(8)
DIM = sum(int(np.prod(SHAPES[k])) for k in NAMES)


def vec_to_tensors(x: np.ndarray) -> TensorDict:
    out: TensorDict = {}
    off = 0
    for k in NAMES:
        n = int(np.prod(SHAPES[k]))
        out[k] = x[off : off + n].reshape(SHAPES[k]).astype(np.float32)
        off += n
    return out


def honest_rows(
    n: int, rng: np.random.Generator, common: float = 0.0, c: np.ndarray | None = None
) -> np.ndarray:
    """Random rows, optionally sharing a common direction ``c`` with weight ``common``."""
    noise = rng.normal(size=(n, DIM)) / np.sqrt(DIM)
    if common and c is not None:
        noise = noise + common * c[None, :]
    return np.asarray(noise)


def sybil_rows(
    k: int,
    rng: np.random.Generator,
    d: np.ndarray,
    noise: float = 0.05,
    common: float = 0.0,
    c: np.ndarray | None = None,
) -> np.ndarray:
    rows = d[None, :] + noise * rng.normal(size=(k, DIM)) / np.sqrt(DIM)
    if common and c is not None:
        rows = rows + common * c[None, :]
    return np.asarray(rows)


def unit(rng: np.random.Generator) -> np.ndarray:
    v = rng.normal(size=DIM)
    return v / np.linalg.norm(v)


def write_round(root: Path, rows: np.ndarray, *, round_id: str = "round-000") -> Path:
    """Write a round folder with declared hashes in the manifest."""
    rdir = root / round_id
    upd = rdir / "updates"
    upd.mkdir(parents=True, exist_ok=True)
    declared = {}
    for i, x in enumerate(rows):
        cid = f"client-{i:02d}"
        t = vec_to_tensors(x)
        meta = build_metadata(
            t,
            client_id=cid,
            round_id=round_id,
            model_spec=SPEC_NAME,
            lora_r=8,
            lora_alpha=16,
            n_samples=10,
        )
        save_artifact(upd / f"{cid}.safetensors", t, meta)
        declared[cid] = sha256_file(upd / f"{cid}.safetensors")
    g = vec_to_tensors(np.zeros(DIM))
    save_artifact(
        rdir / "global_in.safetensors",
        g,
        build_metadata(
            g,
            client_id="coordinator",
            round_id=round_id,
            model_spec=SPEC_NAME,
            lora_r=8,
            lora_alpha=16,
            kind="global_adapter",
        ),
    )
    (rdir / "manifest.json").write_text(json.dumps({"declared_sha256": declared}))
    return rdir


def redeclare(rdir: Path) -> None:
    """Refresh declared hashes after a fixture deliberately modified files."""
    m = json.loads((rdir / "manifest.json").read_text())
    m["declared_sha256"] = {p.stem: sha256_file(p) for p in (rdir / "updates").iterdir()}
    (rdir / "manifest.json").write_text(json.dumps(m))


def write_named_round(
    root: Path,
    rows: dict[str, np.ndarray],
    *,
    round_id: str,
    n_samples: dict[str, int] | None = None,
    global_in: TensorDict | None = None,
) -> Path:
    """Like ``write_round``, for rows keyed by node id (I-28). ``n_samples`` defaults to 10 per
    update, as in ``write_round``; ``global_in`` defaults to zeros."""
    rdir = root / round_id
    upd = rdir / "updates"
    upd.mkdir(parents=True, exist_ok=True)
    declared = {}
    for cid in sorted(rows):
        t = vec_to_tensors(rows[cid])
        meta = build_metadata(
            t,
            client_id=cid,
            round_id=round_id,
            model_spec=SPEC_NAME,
            lora_r=8,
            lora_alpha=16,
            n_samples=(n_samples or {}).get(cid, 10),
        )
        save_artifact(upd / f"{cid}.safetensors", t, meta)
        declared[cid] = sha256_file(upd / f"{cid}.safetensors")
    g = global_in if global_in is not None else vec_to_tensors(np.zeros(DIM))
    save_artifact(
        rdir / "global_in.safetensors",
        g,
        build_metadata(
            g,
            client_id="coordinator",
            round_id=round_id,
            model_spec=SPEC_NAME,
            lora_r=8,
            lora_alpha=16,
            kind="global_adapter",
        ),
    )
    (rdir / "manifest.json").write_text(json.dumps({"declared_sha256": declared}))
    return rdir
