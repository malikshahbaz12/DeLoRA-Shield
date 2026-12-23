"""Which exact open-source model and data set a run used (N-12).

A name such as ``distilbert-base-uncased`` can stand for other files tomorrow. The commit on the
Hugging Face Hub and the sha256 of the weights cannot. The commit is read from the local hub cache,
where transformers and datasets load from: its ``main`` reference is what both take when no version
is asked for. The weights are hashed from the file itself. Nothing is asked over the network, and
what the cache does not say stays None.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from delora_common.hashing import sha256_file
from delora_common.registry import get_spec

#: In the order transformers looks for them.
WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")


def _cached_repo(hf_id: str, kind: Literal["models", "datasets"]) -> Path | None:
    try:
        from huggingface_hub import constants
    except ImportError:  # a host that only runs the firewall has no model libraries
        return None
    return Path(constants.HF_HUB_CACHE) / "--".join([kind, *hf_id.split("/")])


def _revision(repo: Path | None) -> str | None:
    if repo is None:
        return None
    try:
        return (repo / "refs" / "main").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


@lru_cache(maxsize=8)
def _sha256(path: Path, size: int, mtime_ns: int) -> str:
    """Gigabytes of weights are read once per process, and again only if the file changes."""
    return sha256_file(path)


def _weights_sha256(snapshot: Path) -> str | None:
    for name in WEIGHT_FILES:
        try:
            path = (snapshot / name).resolve(strict=True)
        except OSError:
            continue
        stat = path.stat()
        return _sha256(path, stat.st_size, stat.st_mtime_ns)
    return None


def model_source(name: str) -> dict[str, str | None] | None:
    """The open-source model behind a registry name; None for a name the registry does not know."""
    try:
        spec = get_spec(name)
    except KeyError:
        return None
    repo = _cached_repo(spec.hf_id, "models")
    revision = _revision(repo)
    weights = None if repo is None or revision is None else repo / "snapshots" / revision
    return {
        "name": spec.name,
        "hf_id": spec.hf_id,
        "revision": revision,
        "weights_sha256": None if weights is None else _weights_sha256(weights),
    }


def dataset_source(hf_id: str) -> dict[str, str | None]:
    return {"hf_id": hf_id, "revision": _revision(_cached_repo(hf_id, "datasets"))}


def run_sources(config: Mapping[str, Any]) -> dict[str, Any]:
    """``{"model": ..., "dataset": ...}`` of an experiment config; None for what it does not name."""
    model, data = config.get("model"), config.get("data")
    dataset = data.get("dataset") if isinstance(data, Mapping) else None
    return {
        "model": model_source(model) if isinstance(model, str) else None,
        "dataset": dataset_source(dataset) if isinstance(dataset, str) else None,
    }
