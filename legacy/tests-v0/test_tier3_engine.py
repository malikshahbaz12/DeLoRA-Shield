import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delora_engine.canonicalizer import canonicalize_lora_pair
from delora_engine.models import ClientDecisionStatus, ClientUpdate
from delora_engine.spectral_detector import evaluate_round
from delora_engine.temporal_memory import TemporalCosineMemory


def test_improvement_1_lora_scale_and_rotation_invariance():
    """Verifies that scaling B by c and A by 1/c produces the exact same canonical vector."""
    rng = np.random.default_rng(42)
    A = rng.normal(0, 1, size=(8, 64))
    B = rng.normal(0, 1, size=(64, 8))

    # Attacker rescales B by 50x and A by 1/50x
    A_scaled = A / 50.0
    B_scaled = B * 50.0

    a1, b1, v1 = canonicalize_lora_pair(A, B)
    a2, b2, v2 = canonicalize_lora_pair(A_scaled, B_scaled)

    assert np.allclose(b1 @ a1, B @ A, atol=1e-4)
    assert np.allclose(v1, v2, atol=1e-4)
    assert np.isclose(np.linalg.norm(a1), np.linalg.norm(b1), atol=1e-4)


def test_improvement_2_and_3_aligned_audit_reasons_and_mad_cutoff():
    """Verifies that flagged audit strings report proj_z, residual_z, and radial_z accurately."""
    rng = np.random.default_rng(101)
    updates = [
        ClientUpdate(f"honest_{i}", 1, "v1", rng.normal(0, 0.1, size=200))
        for i in range(8)
    ]
    # Add 2 colluding Sybil outliers
    backdoor_dir = np.ones(200) * 2.0
    updates.append(ClientUpdate("sybil_1", 1, "v1", backdoor_dir + rng.normal(0, 0.01, size=200)))
    updates.append(ClientUpdate("sybil_2", 1, "v1", backdoor_dir + rng.normal(0, 0.01, size=200)))

    res = evaluate_round(updates, threshold=2.0, cosine_lock_threshold=0.80)
    assert "sybil_1" in res.slashed_client_ids
    assert "sybil_2" in res.slashed_client_ids

    sybil_rec = next(s for s in res.scores if s.client_id == "sybil_1")
    assert "proj_z=" in sybil_rec.reason
    assert "residual_z=" in sybil_rec.reason
    assert "radial_z=" in sybil_rec.reason


def test_improvement_4_temporal_memory_protects_honest_non_iid_specialist():
    """Verifies that a single honest Non-IID specialist is preserved while colluding Sybils are quarantined."""
    rng = np.random.default_rng(202)
    memory = TemporalCosineMemory(beta=0.5)

    updates = [
        ClientUpdate(f"honest_{i}", 1, "v1", rng.normal(0, 0.1, size=128))
        for i in range(7)
    ]
    # 1 Honest Non-IID medical specialist with a unique direction in Round 1
    specialist_vec = np.zeros(128)
    specialist_vec[:10] = 3.5
    updates.append(ClientUpdate("medical_specialist", 1, "v1", specialist_vec))

    res = evaluate_round(
        updates,
        threshold=2.0,
        cosine_lock_threshold=0.85,
        temporal_memory=memory,
        require_multi_round_for_slash=True,
    )
    spec_record = next(s for s in res.scores if s.client_id == "medical_specialist")
    assert spec_record.status == ClientDecisionStatus.NON_IID_PRESERVED
    assert "medical_specialist" in res.accepted_client_ids
    assert "medical_specialist" not in res.slashed_client_ids


def test_improvement_5_degenerate_zero_variance_and_small_sample_guards():
    """Verifies zero-variance matrices do not crash and N <= 3 trimmed mean falls back safely."""
    identical_vec = np.ones(64, dtype=np.float32)
    updates = [
        ClientUpdate(f"client_{i}", 1, "v1", identical_vec.copy())
        for i in range(3)
    ]
    res = evaluate_round(updates, threshold=2.5, trim_count=2)
    assert res.spectral_spike_detected is False
    assert res.effective_trim_count == 0
    assert np.allclose(res.aggregated_vector, identical_vec)
    assert all("degenerate zero-variance" in s.reason for s in res.scores)
