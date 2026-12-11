"""Verdict construction with evidence hashes (ADR-007). Types come from delora_common.schemas."""

from __future__ import annotations

from typing import Any, Literal

from delora_common.hashing import sha256_json
from delora_common.policy import FirewallPolicy, policy_hash
from delora_common.schemas import Verdict, VerdictRecord

__all__ = ["Verdict", "VerdictRecord", "make_record"]


def make_record(
    *,
    client_id: str,
    round_id: str,
    verdict: Verdict,
    stage: Literal["stage0", "stage1", "stage2"],
    policy: FirewallPolicy,
    file_sha256: str,
    scores: dict[str, float] | None = None,
    reasons: list[str] | None = None,
    round_evidence: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> VerdictRecord:
    """Build a record whose ``evidence_hash`` commits to the inputs and scores used.

    evidence = sha256(canonical JSON of client, round, file hash, verdict, scores, reasons,
    round-level evidence, policy hash). Anyone holding the same inputs can recompute it.
    """
    ph = policy_hash(policy)
    sc = {k: float(v) for k, v in (scores or {}).items()}
    rs = list(reasons or [])
    evidence = {
        "client_id": client_id,
        "round_id": round_id,
        "file_sha256": file_sha256,
        "verdict": verdict.value,
        "scores": sc,
        "reasons": rs,
        "round": round_evidence or {},
        "policy_hash": ph,
    }
    return VerdictRecord(
        client_id=client_id,
        round_id=round_id,
        verdict=verdict,
        stage=stage,
        scores=sc,
        reasons=rs,
        policy_version=policy.version,
        policy_hash=ph,
        evidence_hash=sha256_json(evidence),
        extra={"file_sha256": file_sha256, **(extra or {})},
    )
