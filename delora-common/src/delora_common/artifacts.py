"""Adapter artifact I/O (IF-COMMON-1). Safetensors only (ADR-004): no pickle anywhere.

File format: a standard safetensors file whose header ``__metadata__`` holds one key,
``delora``, with the JSON-encoded :class:`~delora_common.schemas.UpdateMetadata`.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from safetensors.numpy import load_file, save_file

from delora_common.hashing import tensors_content_hash
from delora_common.schemas import ArtifactKind, UpdateMetadata

METADATA_KEY = "delora"
TensorDict = dict[str, npt.NDArray[np.float32]]

# safetensors refuses headers above 100 MB; we cap far lower to bound parsing work.
MAX_HEADER_BYTES = 16 * 1024 * 1024

# What a stranger's header may say. The largest adapter of the registry has 88 tensors with names
# of 60 characters; without limits the header's own words would fill the audit log.
MAX_TENSORS = 1024
MAX_NAME_CHARS = 256
MAX_DTYPE_CHARS = 16
MAX_DIMENSIONS = 8
MAX_ERROR_CHARS = 300


class ArtifactError(ValueError):
    """Raised when an artifact cannot be read as a DeLoRA safetensors file."""


def build_metadata(
    tensors: TensorDict,
    *,
    client_id: str,
    round_id: str,
    model_spec: str,
    lora_r: int,
    lora_alpha: float,
    n_samples: int = 0,
    kind: ArtifactKind = "update_delta",
) -> UpdateMetadata:
    """Create metadata for ``tensors``, including their content digest."""
    return UpdateMetadata(
        kind=kind,
        client_id=client_id,
        round_id=round_id,
        model_spec=model_spec,
        lora_r=lora_r,
        lora_alpha=lora_alpha,
        n_samples=n_samples,
        tensor_shapes={k: list(v.shape) for k, v in sorted(tensors.items())},
        content_sha256=tensors_content_hash(tensors),
    )


def save_artifact(path: str | Path, tensors: TensorDict, meta: UpdateMetadata) -> Path:
    """Write ``tensors`` with ``meta`` to ``path`` (must end in .safetensors)."""
    p = Path(path)
    if p.suffix != ".safetensors":
        raise ArtifactError(f"Artifacts must use the .safetensors extension, got {p.name}")
    if set(meta.tensor_shapes) != set(tensors):
        raise ArtifactError("Metadata tensor list does not match the tensors being saved")
    p.parent.mkdir(parents=True, exist_ok=True)
    contiguous = {k: np.ascontiguousarray(v) for k, v in tensors.items()}
    save_file(contiguous, str(p), metadata={METADATA_KEY: meta.model_dump_json()})
    return p


def _check_tensor(entry: dict[str, Any]) -> bool:
    dtype, shape = entry.get("dtype"), entry.get("shape")
    return (
        isinstance(dtype, str)
        and len(dtype) <= MAX_DTYPE_CHARS
        and isinstance(shape, list)
        and len(shape) <= MAX_DIMENSIONS
        and all(type(n) is int and 0 <= n < 2**63 for n in shape)
    )


def read_header(path: str | Path) -> dict[str, Any]:
    """Parse only the safetensors JSON header (no tensor data is read).

    The file may come from a stranger, so every way in which a header can be wrong ends in the one
    error that callers expect. Any other error would stop the judging of a whole round.

    Raises:
        ArtifactError: if the file is not a well-formed safetensors file.
    """
    p = Path(path)
    with p.open("rb") as fh:
        prefix = fh.read(8)
        if len(prefix) != 8:
            raise ArtifactError("file too short for a safetensors header")
        (n,) = struct.unpack("<Q", prefix)
        if n == 0 or n > MAX_HEADER_BYTES:
            raise ArtifactError(f"implausible safetensors header length {n}")
        raw = fh.read(n)
    if len(raw) != n:
        raise ArtifactError("truncated safetensors header")
    try:
        header = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError) as exc:  # also no text, too long a number, too deep a nest
        raise ArtifactError(f"header is not valid JSON: {exc}"[:MAX_ERROR_CHARS]) from exc
    if not isinstance(header, dict):
        raise ArtifactError("header is not a JSON object")
    if len(header) > MAX_TENSORS + 1:
        raise ArtifactError(f"header names {len(header)} tensors, more than {MAX_TENSORS}")
    for name, entry in header.items():
        if len(name) > MAX_NAME_CHARS:
            raise ArtifactError(f"a tensor's name has {len(name)} characters")
        if not isinstance(entry, dict) or not (name == "__metadata__" or _check_tensor(entry)):
            raise ArtifactError(f"header entry {name!r} is not one of safetensors")
    return header


def read_metadata(path: str | Path) -> UpdateMetadata:
    """Return the DeLoRA metadata of an artifact (header only)."""
    header = read_header(path)
    meta = header.get("__metadata__") or {}
    if METADATA_KEY not in meta:
        raise ArtifactError(f"missing '{METADATA_KEY}' metadata in safetensors header")
    return UpdateMetadata.model_validate_json(meta[METADATA_KEY])


def load_artifact(path: str | Path) -> tuple[TensorDict, UpdateMetadata]:
    """Load tensors (as float32 NumPy arrays) and metadata."""
    meta = read_metadata(path)
    try:
        raw = load_file(str(path))
    except Exception as exc:  # safetensors raises its own error types
        raise ArtifactError(f"cannot load tensors: {exc}"[:MAX_ERROR_CHARS]) from exc
    tensors: TensorDict = {k: np.asarray(v, dtype=np.float32) for k, v in raw.items()}
    return tensors, meta
