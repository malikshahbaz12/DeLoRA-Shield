"""
DeLoRA-Shield Tier 3 Spectral Defense Engine Package
File: delora_engine/__init__.py
"""

from .models import (
    ClientDecisionStatus,
    ClientUpdate,
    ClientScoreRecord,
    RoundEvaluationResult,
)
from .canonicalizer import (
    canonicalize_lora_pair,
    validate_client_updates,
)
from .temporal_memory import TemporalCosineMemory
from .aggregation import robust_aggregate
from .spectral_detector import evaluate_round
from .crypto_commitment import (
    compute_canonical_payload_hash,
    compute_context_bound_commitment,
    SERIALIZATION_VERSION,
)
from .adapter_pipeline import AdapterPipeline
from .policy_engine import (
    PolicyEngine,
    SecurityProfile,
    SecurityProfileConfig,
    PREDEFINED_PROFILES,
)
from .compliance_engine import (
    AuditCertificate,
    generate_audit_certificate,
    save_certificate_to_file,
    verify_certificate_integrity,
    compute_sha256_merkle_root,
)

__all__ = [
    "ClientDecisionStatus",
    "ClientUpdate",
    "ClientScoreRecord",
    "RoundEvaluationResult",
    "canonicalize_lora_pair",
    "validate_client_updates",
    "TemporalCosineMemory",
    "robust_aggregate",
    "evaluate_round",
    "compute_canonical_payload_hash",
    "compute_context_bound_commitment",
    "SERIALIZATION_VERSION",
    "AdapterPipeline",
    "PolicyEngine",
    "SecurityProfile",
    "SecurityProfileConfig",
    "PREDEFINED_PROFILES",
    "AuditCertificate",
    "generate_audit_certificate",
    "save_certificate_to_file",
    "verify_certificate_integrity",
    "compute_sha256_merkle_root",
]
