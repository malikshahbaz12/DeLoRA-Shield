"""Shared schemas: update-artifact metadata, verdicts and verdict records (IF-COMMON-1..3)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ARTIFACT_SCHEMA_VERSION = "1.0"

ArtifactKind = Literal["update_delta", "global_adapter", "coordinator_reference"]


class Verdict(StrEnum):
    """Firewall verdicts.

    ALLOW: merged. QUARANTINE: excluded this round, kept under watch (suspicion only).
    BLOCK: excluded and slashed (needs spike AND persistent direction; M4/M5).
    REJECT: failed Stage 0 validation; never reached the math.
    """

    ALLOW = "ALLOW"
    QUARANTINE = "QUARANTINE"
    BLOCK = "BLOCK"
    REJECT = "REJECT"


class UpdateMetadata(BaseModel):
    """Metadata stored as JSON in the safetensors header under the key ``delora``.

    ``content_sha256`` is the tensor-content digest (see ``hashing.tensors_content_hash``).
    The *file* digest cannot live inside the file; it is declared in the round manifest
    (and, from M5, in the on-chain commitment).
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = ARTIFACT_SCHEMA_VERSION
    kind: ArtifactKind = "update_delta"
    client_id: str = Field(..., min_length=1)
    round_id: str = Field(..., min_length=1)
    model_spec: str
    lora_r: int = Field(..., gt=0)
    lora_alpha: float = Field(..., gt=0)
    n_samples: int = Field(0, ge=0)
    tensor_shapes: dict[str, list[int]]
    content_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")


class VerdictRecord(BaseModel):
    """One firewall decision for one client in one round."""

    model_config = ConfigDict(extra="forbid")

    client_id: str
    round_id: str
    verdict: Verdict
    stage: Literal["stage0", "stage1", "stage2"]
    scores: dict[str, float] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    policy_version: str
    policy_hash: str
    evidence_hash: str
    extra: dict[str, Any] = Field(default_factory=dict)


ROUND_RESULT_SCHEMA_VERSION = "1.0"


class Threshold(BaseModel):
    """The deciding Stage 1 threshold of a run and how it was derived."""

    model_config = ConfigDict(extra="forbid")

    value: float
    method: str  # e.g. "null p99" (99th percentile of all-honest rounds + margin, ADR-010/012)
    statistic: str  # the quantity compared with ``value``: spectral_ratio | projected_peer


class RoundResult(BaseModel):
    """``runs/<exp>/<round>/round_result.json`` (I-13, IF-ENGINE-4).

    Values Stage 0/1 already hold for the round's primary firewall run, nothing recomputed.
    No ground truth (ADR-006). ``stage1`` fields are null when Stage 1 did not run.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = ROUND_RESULT_SCHEMA_VERSION
    experiment: str
    round_id: str
    n_clients: int
    representation: str | None
    centring: str | None
    decision_rule: str | None
    eigenvalues: list[float] | None  # sorted descending
    spectral_ratio: float | None  # lambda1 / sum(lambda)
    gap: float | None  # lambda1 / lambda2; null when lambda2 = 0
    threshold: Threshold | None
    #: Left out for every policy that judges, so those files and answers are what they always were.
    measured_only: str | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description="The score whose threshold is infinite: the policy measures it, nothing can "
        "pass, and `threshold` is null. Absent for a policy that judges.",
    )
    stage1_ms: float | None
    policy_version: str
    policy_hash: str
    verdict_counts: dict[str, int]  # ALLOW, QUARANTINE, REJECT, BLOCK
    simulated: bool
    simulated_source: Literal["manifest", "legacy_simulator_manifest", "absent"]
    run_tag: str | None = None
    source: Literal["pipeline", "backfill"]
    created_utc: str

    @model_validator(mode="before")
    @classmethod
    def _infinite_threshold(cls, data: Any) -> Any:
        """JSON has no infinity: before ``measured_only``, an infinite threshold was written with
        the value null. Such a file says the same."""
        if isinstance(data, dict):
            t = data.get("threshold")
            if isinstance(t, dict) and "value" in t and t["value"] is None:
                return {**data, "threshold": None, "measured_only": t.get("statistic")}
        return data
