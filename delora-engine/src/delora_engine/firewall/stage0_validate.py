"""Firewall Stage 0: structural validation before any math runs (I-10, ADR-004).

Each rule has an id and a reason code; a failed rule produces verdict REJECT. Rules are driven
by the policy (limits) and the model registry (expected tensor names and shapes).

| Rule  | Check                                                        | Reason code        |
|-------|--------------------------------------------------------------|--------------------|
| S0-01 | extension is allowed (.safetensors only; pickle rejected)    | EXT_NOT_ALLOWED    |
| S0-02 | file size <= policy.stage0.max_file_bytes                    | FILE_TOO_LARGE     |
| S0-03 | safetensors header parses                                    | PARSE_ERROR        |
| S0-04 | DeLoRA metadata present and valid                            | METADATA_INVALID   |
| S0-05 | metadata client_id / round_id match the submission slot      | ID_MISMATCH        |
| S0-06 | metadata model spec, rank and kind match the policy          | SPEC_MISMATCH      |
| S0-07 | tensor names are exactly the registry's q/v adapter tensors  | TENSOR_NAMES       |
| S0-08 | tensor shapes match rank r and the model dimensions          | TENSOR_SHAPE       |
| S0-09 | tensor dtypes are allowed                                    | DTYPE_NOT_ALLOWED  |
| S0-10 | file sha256 equals the hash declared in the round manifest   | HASH_MISMATCH      |
| S0-11 | tensor data loads and is all finite (no NaN / Inf)           | NON_FINITE         |
| S0-12 | tensor content digest equals metadata content_sha256         | CONTENT_MISMATCH   |
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

import numpy as np
from pydantic import ValidationError

from delora_common.artifacts import ArtifactError, TensorDict, load_artifact, read_header
from delora_common.hashing import sha256_file, tensors_content_hash
from delora_common.policy import FirewallPolicy
from delora_common.registry import get_spec
from delora_common.schemas import UpdateMetadata


class ReasonCode(StrEnum):
    """Stage 0 reason codes (stable identifiers used in the audit log)."""

    EXT_NOT_ALLOWED = "S0-01:EXT_NOT_ALLOWED"
    FILE_TOO_LARGE = "S0-02:FILE_TOO_LARGE"
    PARSE_ERROR = "S0-03:PARSE_ERROR"
    METADATA_INVALID = "S0-04:METADATA_INVALID"
    ID_MISMATCH = "S0-05:ID_MISMATCH"
    SPEC_MISMATCH = "S0-06:SPEC_MISMATCH"
    TENSOR_NAMES = "S0-07:TENSOR_NAMES"
    TENSOR_SHAPE = "S0-08:TENSOR_SHAPE"
    DTYPE_NOT_ALLOWED = "S0-09:DTYPE_NOT_ALLOWED"
    HASH_MISMATCH = "S0-10:HASH_MISMATCH"
    NON_FINITE = "S0-11:NON_FINITE"
    CONTENT_MISMATCH = "S0-12:CONTENT_MISMATCH"


@dataclass
class Stage0Result:
    """Outcome of validating one submitted file."""

    client_id: str
    path: Path
    file_sha256: str
    reasons: list[str] = field(default_factory=list)
    meta: UpdateMetadata | None = None
    tensors: TensorDict | None = None

    @property
    def ok(self) -> bool:
        return not self.reasons


def _fail(res: Stage0Result, code: ReasonCode, detail: str) -> Stage0Result:
    res.reasons.append(f"{code.value} {detail}".strip())
    return res


def validate_update(
    path: str | Path,
    *,
    round_id: str,
    policy: FirewallPolicy,
    declared_sha256: dict[str, str] | None,
) -> Stage0Result:
    """Run every Stage 0 rule on one file. The submission slot (client id) is the file stem.

    Rules stop at the first failure that makes later checks meaningless (S0-01..S0-04);
    after that, all structural failures are collected so the audit log explains everything.
    """
    p = Path(path)
    cid = p.stem
    res = Stage0Result(client_id=cid, path=p, file_sha256=sha256_file(p))
    s0 = policy.stage0

    if p.suffix not in s0.allowed_extensions:
        return _fail(res, ReasonCode.EXT_NOT_ALLOWED, f"extension {p.suffix!r} (ADR-004)")
    size = p.stat().st_size
    if size > s0.max_file_bytes:
        return _fail(res, ReasonCode.FILE_TOO_LARGE, f"{size} > {s0.max_file_bytes} bytes")
    try:
        header = read_header(p)
    except ArtifactError as exc:
        return _fail(res, ReasonCode.PARSE_ERROR, str(exc))
    raw_meta = (header.get("__metadata__") or {}).get("delora")
    if raw_meta is None:
        return _fail(res, ReasonCode.METADATA_INVALID, "no 'delora' metadata")
    try:
        meta = UpdateMetadata.model_validate_json(raw_meta)
    except ValidationError as exc:
        return _fail(res, ReasonCode.METADATA_INVALID, f"{exc.error_count()} schema error(s)")
    res.meta = meta

    if meta.client_id != cid or meta.round_id != round_id:
        _fail(
            res,
            ReasonCode.ID_MISMATCH,
            f"metadata ({meta.client_id}, {meta.round_id}) != slot ({cid}, {round_id})",
        )
    if (
        meta.model_spec != policy.model
        or meta.lora_r != policy.lora_r
        or meta.kind != "update_delta"
    ):
        _fail(
            res,
            ReasonCode.SPEC_MISMATCH,
            f"({meta.model_spec}, r={meta.lora_r}, {meta.kind}) != "
            f"({policy.model}, r={policy.lora_r}, update_delta)",
        )
    expected = get_spec(policy.model).adapter_tensor_shapes(policy.lora_r)
    entries = {k: v for k, v in header.items() if k != "__metadata__"}
    if set(entries) != set(expected):
        extra = sorted(set(entries) - set(expected))[:3]
        missing = sorted(set(expected) - set(entries))[:3]
        _fail(res, ReasonCode.TENSOR_NAMES, f"unexpected={extra} missing={missing}")
    bad_shape = [
        k for k, v in entries.items() if k in expected and tuple(v.get("shape", ())) != expected[k]
    ]
    if bad_shape:
        k = bad_shape[0]
        _fail(
            res,
            ReasonCode.TENSOR_SHAPE,
            f"{len(bad_shape)} tensor(s), e.g. {k}: {entries[k].get('shape')} != {list(expected[k])}",
        )
    bad_dtype = sorted({str(v.get("dtype")) for v in entries.values()} - set(s0.allowed_dtypes))
    if bad_dtype:
        _fail(res, ReasonCode.DTYPE_NOT_ALLOWED, f"{bad_dtype} not in {s0.allowed_dtypes}")
    if s0.require_declared_hash:
        declared = (declared_sha256 or {}).get(cid)
        if declared is None:
            _fail(res, ReasonCode.HASH_MISMATCH, "no declared sha256 for this client")
        elif declared != res.file_sha256:
            _fail(res, ReasonCode.HASH_MISMATCH, "file sha256 differs from declaration")
    if res.reasons:
        return res

    try:
        tensors, _ = load_artifact(p)
    except ArtifactError as exc:
        return _fail(res, ReasonCode.PARSE_ERROR, str(exc))
    non_finite = [k for k, v in tensors.items() if not np.isfinite(v).all()]
    if non_finite:
        return _fail(
            res, ReasonCode.NON_FINITE, f"{len(non_finite)} tensor(s), e.g. {non_finite[0]}"
        )
    # Hash the tensors exactly as stored (load_artifact upcasts to float32 for the math).
    if tensors_content_hash(_as_stored(p)) != meta.content_sha256:
        return _fail(res, ReasonCode.CONTENT_MISMATCH, "content digest differs from metadata")
    res.tensors = tensors
    return res


def _as_stored(path: Path) -> TensorDict:
    from safetensors.numpy import load_file

    return dict(load_file(str(path)))
