"""Hashing helpers: file digests, canonical JSON and tensor-content digests.

All digests are lowercase hex SHA-256. Canonical JSON = sorted keys, no whitespace, UTF-8.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

_CHUNK = 1 << 20


def sha256_bytes(data: bytes) -> str:
    """Return the SHA-256 hex digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    """Return the SHA-256 hex digest of a file, streamed in 1 MiB chunks."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> str:
    """Serialise ``obj`` deterministically (sorted keys, compact separators)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_json(obj: Any) -> str:
    """SHA-256 of the canonical JSON form of ``obj``."""
    return sha256_bytes(canonical_json(obj).encode("utf-8"))


def tensors_content_hash(tensors: Mapping[str, npt.NDArray[Any]]) -> str:
    """Digest of a tensor dict that is independent of file layout.

    Covers, in sorted name order: name, dtype, shape and the C-contiguous little-endian bytes.
    Used as ``content_sha256`` inside the safetensors header (a file cannot contain its own
    file hash, so the file hash is declared outside the file, in the round manifest).
    """
    h = hashlib.sha256()
    for name in sorted(tensors):
        arr = np.ascontiguousarray(tensors[name])
        if arr.dtype.byteorder == ">":
            arr = arr.byteswap().view(arr.dtype.newbyteorder("<"))
        h.update(name.encode("utf-8"))
        h.update(b"\x00")
        h.update(str(arr.dtype.str).encode("ascii"))
        h.update(str(tuple(arr.shape)).encode("ascii"))
        h.update(arr.tobytes())
    return h.hexdigest()
