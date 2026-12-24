"""GET .../rounds/{round}/projection (IF-API-7): 3-D PCA of the round's Stage 1 client matrix.

The matrix comes from the engine's own builder, ``stage1_spectral.client_matrix()``, with the
representation and centring recorded in ``round_result.json``; nothing here re-implements
Stage 1 preprocessing. Only clients that passed Stage 0 (Stage 1's input) are projected.

The result is cached in ``<round>/projection.json`` under ``input_hash``: sha256 of the update
file hashes, the round_result.json hash and every projection setting (including the
scikit-learn version). A changed input or setting misses the cache; an unwritable RUNS_DIR
serves uncached results (``cache: disabled``).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.decomposition import PCA

from delora_api import service
from delora_api.index import RunIndex
from delora_api.problems import ProblemError, removed
from delora_api.readers import file_sha256, read_json
from delora_api.schemas import Projection, ProjectionPoint
from delora_common.artifacts import ArtifactError, load_artifact
from delora_common.hashing import sha256_json
from delora_common.registry import get_spec
from delora_engine.firewall.round_result import FILE_NAME
from delora_engine.firewall.stage1_spectral import client_matrix

CACHE_FILE = "projection.json"
N_COMPONENTS = 3
RANDOM_STATE = 0
METHOD = "sklearn.PCA(svd_solver=full) on client_matrix().centred; normalised = raw / max|raw|"


def compute(
    ids: list[str], updates: list[Any], spec_name: str, lora_r: int, centring: str
) -> tuple[list[str], np.ndarray, list[float]]:
    """(sorted ids, coordinates (n, 3), explained variance ratio): the direct computation."""
    cm = client_matrix(ids, updates, get_spec(spec_name), lora_r=lora_r, centring=centring)
    k = min(N_COMPONENTS, *cm.centred.shape)
    pca = PCA(n_components=k, svd_solver="full", random_state=RANDOM_STATE)
    coords = pca.fit_transform(cm.centred)
    if k < N_COMPONENTS:
        coords = np.pad(coords, ((0, 0), (0, N_COMPONENTS - k)))
    return cm.client_ids, coords, [float(v) for v in pca.explained_variance_ratio_]


def _write_atomic(path: Path, payload: dict[str, Any]) -> bool:
    try:
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".projection-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def projection(index: RunIndex, run_id: str, round_id: str) -> Projection:
    detail = service.round_detail(index, run_id, round_id)
    rr = detail.result
    entry = index.get(run_id)
    assert entry is not None  # round_detail resolved it
    rdir = entry.path / detail.round_id
    if rr.representation != "factors" or rr.centring is None:
        raise ProblemError(
            422,
            "projection-unsupported",
            f"projection needs the factors representation (this run: {rr.representation})",
        )
    rows = service.clients(index, run_id, round_id).items
    passed = [r for r in rows if r.stage0.passed]
    excluded = sorted(r.client_id for r in rows if not r.stage0.passed)
    if len(passed) < 2:
        raise ProblemError(422, "too-few-clients", "fewer than 2 clients reached Stage 1")
    files = {r.client_id: rdir / "updates" / f"{r.client_id}.safetensors" for r in passed}
    for cid, p in files.items():
        if not p.is_file() or not p.resolve().is_relative_to(rdir.resolve()):
            raise ProblemError(404, "update-missing", f"update file of '{cid}' is missing")
    key = {
        "files": {cid: file_sha256(p) for cid, p in sorted(files.items())},
        "round_result": file_sha256(rdir / FILE_NAME),
        "representation": rr.representation,
        "centring": rr.centring,
        "n_components": N_COMPONENTS,
        "random_state": RANDOM_STATE,
        "method": METHOD,
        "sklearn": sklearn.__version__,
    }
    input_hash = sha256_json(key)
    cache_path = rdir / CACHE_FILE
    cached = read_json(cache_path)
    if isinstance(cached, dict) and cached.get("input_hash") == input_hash:
        return Projection.model_validate({**cached, "cache": "hit"})

    try:
        loaded = [load_artifact(files[r.client_id]) for r in passed]
    except ArtifactError:
        if all(p.is_file() for p in files.values()):
            raise
        raise removed() from None
    meta = loaded[0][1]
    ids, coords, evr = compute(
        [r.client_id for r in passed],
        [t for t, _ in loaded],
        meta.model_spec,
        meta.lora_r,
        rr.centring,
    )
    scale = float(np.abs(coords).max())
    norm = coords / scale if scale > 0 else np.zeros_like(coords)
    verdict = {r.client_id: r.verdict for r in passed}
    result = Projection(
        experiment_id=entry.id,
        round_id=rdir.name,
        representation=rr.representation,
        centring=rr.centring,
        n_components=len(evr),
        random_state=RANDOM_STATE,
        explained_variance_ratio=evr,
        points=[
            ProjectionPoint(
                client_id=cid,
                verdict=verdict[cid],
                raw=[float(v) for v in coords[i]],
                normalised=[float(v) for v in norm[i]],
            )
            for i, cid in enumerate(ids)
        ],
        excluded=excluded,
        input_hash=input_hash,
        cache="miss",
    )
    payload = result.model_dump(mode="json", exclude={"cache"})
    if not _write_atomic(cache_path, payload):
        return result.model_copy(update={"cache": "disabled"})
    return result
