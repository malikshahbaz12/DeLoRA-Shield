"""Firewall policy (ADR-007): every threshold in one versioned YAML file, like a firewall ruleset.

Every verdict records ``policy.version`` and :func:`policy_hash`, so a decision can always be
traced back to the exact ruleset that produced it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from delora_common.hashing import sha256_json

_SEMVER = r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Stage0Policy(_Strict):
    """Stage 0 validation limits (I-10)."""

    allowed_extensions: list[str] = Field(
        default_factory=lambda: [".safetensors"], description="Only safetensors (ADR-004)."
    )
    max_file_bytes: int = Field(
        64 * 1024 * 1024, gt=0, description="Reject larger files before parsing."
    )
    allowed_dtypes: list[str] = Field(
        default_factory=lambda: ["F32", "F16", "BF16"], description="safetensors dtype codes."
    )
    require_declared_hash: bool = Field(
        True, description="Reject a file whose sha256 is missing from or differs from the manifest."
    )


# Stage 1 fields added after a policy version was released, each with the value that reproduces
# the earlier behaviour: schema 0.3 (decision rule v2) and schema 0.4 (P2-03 norm bound and
# alignment checks, ADR-021). ``canonical`` omits them while they hold these values.
_STAGE1_ADDED_FIELDS: dict[str, Any] = {
    "decision_rule": "v1",
    "tau_projected_peer": 0.3,
    "norm_bound": False,
    "tau_norm_z": None,
    "alignment": False,
    "tau_align_reference": None,
    "tau_align_cohort": None,
    "alignment_trim": 0.2,
    "sketch_dim": None,
    "sketch_seed": 0,
}


class Stage1Policy(_Strict):
    """Stage 1 spectral analysis settings and thresholds (I-11, ADR-003, ADR-010)."""

    enabled: bool = Field(True, description="False = Stage 1 passes every update (ALLOW).")
    representation: Literal["factors", "product"] = Field(
        "factors", description="factors = dA||dB; product = per-layer dW."
    )
    centring: Literal["none", "mean", "median"] = Field(
        "mean", description="Centring applied before the round-level spectrum."
    )
    top_k: int = Field(1, ge=1, description="Eigenvectors used by the spectral score.")
    peer_neighbours: int = Field(3, ge=1, description="m nearest peers in the peer score.")
    w_spectral: float = Field(
        0.5, ge=0.0, le=1.0, description="Weight of spectral in the combined RANKING score."
    )
    w_peer: float = Field(0.5, ge=0.0, le=1.0, description="Weight of peer in the combined score.")
    tau_ratio: float = Field(
        0.5, gt=0.0, le=1.0, description="Round trigger: lambda1 / sum(lambda) above this."
    )
    tau_peer: float = Field(
        0.8, description="Client rule: peer score above this (null-calibrated, ADR-010)."
    )
    tau_spectral: float = Field(
        0.5, ge=0.0, le=1.0, description="Client rule: spectral score above this (null-calibrated)."
    )
    min_clients: int = Field(
        4, ge=2, description="Fewer validated updates than this: skip Stage 1."
    )
    decision_rule: Literal["v1", "v2"] = Field(
        "v1",
        description="v1 = round spike AND peer AND spectral (ADR-010); v2 = label-skew-projected "
        "peer score above tau_projected_peer (ADR-012; needs the coordinator's class references).",
    )
    tau_projected_peer: float = Field(
        0.3,
        description="v2 client rule: peer score after projecting out the coordinator's class "
        "directions above this (null-calibrated, ADR-012).",
    )

    norm_bound: bool = Field(
        False,
        description="P2-03 (ADR-021): also QUARANTINE a client whose update norm is an upward "
        "outlier, robust z = (norm - cohort median) / (1.4826 MAD) above tau_norm_z. Never REJECT.",
    )
    tau_norm_z: float | None = Field(
        None, description="Norm-bound threshold on the robust z-score (null-calibrated)."
    )
    alignment: bool = Field(
        False,
        description="P2-03 (ADR-021): also QUARANTINE a client whose update points away from the "
        "coordinator's class references or from the rest of the cohort (cosine below the "
        "thresholds). Needs representation 'factors' and the coordinator's class references.",
    )
    tau_align_reference: float | None = Field(
        None,
        description="Lower bound on the cosine to the mean class-reference direction "
        "(null-calibrated).",
    )
    tau_align_cohort: float | None = Field(
        None,
        description="Lower bound on the cosine to the trimmed mean of the OTHER clients' unit "
        "updates (null-calibrated).",
    )
    alignment_trim: float = Field(
        0.2,
        ge=0.0,
        lt=0.5,
        description="Share trimmed from each end, per coordinate, for the cohort trimmed mean.",
    )
    sketch_dim: int | None = Field(
        None,
        ge=16,
        description="P2-02: project the factor rows to this dimension with a seeded random sign "
        "random projection (large adapters only). None = exact (default).",
    )
    sketch_seed: int = Field(0, ge=0, description="Seed of the random sign projection.")

    @model_validator(mode="after")
    def _weights(self) -> Stage1Policy:
        if abs(self.w_spectral + self.w_peer - 1.0) > 1e-9:
            raise ValueError("stage1.w_spectral + stage1.w_peer must equal 1.0")
        if self.decision_rule == "v2" and self.representation != "factors":
            raise ValueError("stage1.decision_rule 'v2' needs representation 'factors' (ADR-012)")
        if self.norm_bound and self.tau_norm_z is None:
            raise ValueError("stage1.norm_bound needs a calibrated stage1.tau_norm_z (ADR-021)")
        if self.alignment:
            if self.tau_align_reference is None or self.tau_align_cohort is None:
                raise ValueError(
                    "stage1.alignment needs calibrated stage1.tau_align_reference and "
                    "stage1.tau_align_cohort (ADR-021)"
                )
            if self.representation != "factors":
                raise ValueError("stage1.alignment needs representation 'factors' (ADR-021)")
        if self.sketch_dim is not None:
            if self.representation != "factors":
                raise ValueError("stage1.sketch_dim needs representation 'factors' (P2-02)")
            if self.centring == "median" or self.alignment:
                raise ValueError(
                    "stage1.sketch_dim cannot be combined with median centring or the alignment "
                    "check: a random projection does not preserve coordinate-wise medians or "
                    "trimmed means (P2-02)"
                )
        return self

    @property
    def needs_references(self) -> bool:
        """Whether Stage 1 needs the coordinator's class references for this policy."""
        return self.decision_rule == "v2" or self.alignment


class AttributionPolicy(_Strict):
    """Attack-attribution rules (P2-04, ADR-017): thresholds fitted on development seeds only.

    Attribution labels flagged clients and never changes a verdict. A rule fires when every one of
    its conditions holds; its score is the smallest condition margin, each margin divided by the
    feature's scale (the robust SD of the feature over honest development clients). A threshold of
    None removes its condition: the fit drops conditions that do not separate their class on the
    development data (Youden J below the fit's minimum).
    """

    noise_norm_z: float | None = Field(..., description="noise_like: norm_z above this, or ...")
    noise_eff_rank: float | None = Field(..., description="... eff_rank_ratio above this and ...")
    noise_cos_abs: float | None = Field(..., description="... |cos_reference| below this.")
    flip_cos_reference: float | None = Field(
        ..., description="sign_flip_like: cos_reference below this"
    )
    flip_cos_trimmed: float | None = Field(..., description="and cos_trimmed_mean below this")
    flip_norm_abs_z: float | None = Field(
        ..., description="and |norm_z| below this (a normal norm)."
    )
    backdoor_eff_rank: float | None = Field(
        ..., description="backdoor_like: eff_rank_ratio below this"
    )
    backdoor_projected_peer: float | None = Field(..., description="and projected_peer above this")
    backdoor_concentration: float | None = Field(
        ..., description="and class_concentration (largest class share of energy) above this."
    )
    ring_cos: float = Field(
        ...,
        description="Two clients are linked when the cosine of their label-skew-projected unit "
        "updates exceeds this; a connected group of at least 2 is a ring.",
    )
    scales: dict[str, float] = Field(
        ..., description="Feature -> robust SD over honest development clients (margin units)."
    )
    top_layers: int = Field(3, ge=1, description="Layers reported, largest share first.")
    fitted_on: str = Field(..., description="Development data and procedure the values came from.")

    @model_validator(mode="after")
    def _scales(self) -> AttributionPolicy:
        need = {"norm_z", "cos_reference", "cos_trimmed_mean", "eff_rank_ratio", "projected_peer"}
        need.add("class_concentration")
        missing = need - set(self.scales)
        if missing:
            raise ValueError(f"attribution.scales lacks {sorted(missing)}")
        if any(v <= 0 for v in self.scales.values()):
            raise ValueError("attribution.scales must be positive")
        return self


class Stage2Policy(_Strict):
    """Stage 2 temporal memory (FR-7, ADR-019): fitted on development seeds only.

    Memory ``H_i(t) = beta H_i(t-1) + (1 - beta) x_i(t)`` over the client's unit label-skew
    residual; BLOCK when Stage 1 quarantined the client this round and
    ``cos(H_i(t-1), x_i(t)) > tau_persist`` held for at least ``k`` consecutive observed rounds.
    Identities that join after the founding cohort are on probation for their first ``k`` rounds.
    """

    beta: float = Field(..., gt=0.0, lt=1.0, description="Momentum of the direction memory.")
    k: int = Field(..., ge=1, description="Persistent rounds needed for BLOCK; probation length.")
    tau_persist: float = Field(
        ...,
        ge=-1.0,
        le=1.0,
        description="Persistence threshold on cos(H_i(t-1), x_i(t)); 1.0 never BLOCKs "
        "(measurement policy).",
    )
    fitted_on: str = Field(..., description="Development data and procedure the values came from.")


class FirewallPolicy(_Strict):
    """A complete, versioned firewall ruleset."""

    version: str = Field(..., pattern=_SEMVER, description="Semantic version of the ruleset.")
    model: str = Field("distilbert", description="Registry key the policy applies to.")
    lora_r: int = Field(8, gt=0, description="Expected LoRA rank (shape checks).")
    stage0: Stage0Policy = Field(default_factory=Stage0Policy)  # type: ignore[arg-type]
    stage1: Stage1Policy = Field(default_factory=Stage1Policy)  # type: ignore[arg-type]
    attribution: AttributionPolicy | None = Field(
        None, description="Attack-attribution rules (P2-04, ADR-017); None = no attribution."
    )
    stage2: Stage2Policy | None = Field(
        None, description="Stage 2 temporal memory (P3-01, ADR-019); None = off (no BLOCK)."
    )

    @model_validator(mode="after")
    def _stage2_needs_v2(self) -> FirewallPolicy:
        if self.stage2 is not None and (
            not self.stage1.enabled or self.stage1.decision_rule != "v2"
        ):
            raise ValueError(
                "stage2 needs stage1 enabled with decision_rule 'v2': its memory is the "
                "label-skew-projected residual (ADR-019)"
            )
        return self

    def canonical(self) -> dict[str, Any]:
        """Canonical dict used for hashing (comments in the YAML do not change the hash).

        Fields added after a policy version was released are omitted while they hold their
        backward-compatible default, so the hash of an already-published ruleset (and therefore
        every audit record that cites it) never changes when the schema grows (ADR-007).
        """
        data = self.model_dump(mode="json")
        s1 = data["stage1"]
        for key, legacy in _STAGE1_ADDED_FIELDS.items():
            if s1.get(key) == legacy:
                s1.pop(key)
        for key in ("attribution", "stage2"):
            if data.get(key) is None:
                data.pop(key, None)
        return data

    def with_stage1(self, **updates: Any) -> FirewallPolicy:
        """Validated copy with Stage 1 fields replaced (used by experiment E-4 variants)."""
        data = self.model_dump()
        data["stage1"].update(updates)
        return FirewallPolicy.model_validate(data)


def load_policy(path: str | Path) -> FirewallPolicy:
    """Load and validate a policy YAML file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Policy file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: policy must be a mapping")
    return FirewallPolicy.model_validate(raw)


def policy_hash(policy: FirewallPolicy) -> str:
    """SHA-256 of the policy's canonical JSON form."""
    return sha256_json(policy.canonical())
