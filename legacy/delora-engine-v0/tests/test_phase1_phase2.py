"""
Unit & Integration Tests for DeLoRA-Shield Phase 1 & Phase 2
File: delora-engine/tests/test_phase1_phase2.py

Tests:
1. Strict validation on ClientUpdate (rejections of <2 updates, duplicates, mixed rounds/models, NaNs/Infs, mismatched shapes)
2. score_updates discrepancy fix: formula, docstring, and audit reason alignment
3. Deterministic canonical serialization & keccak256 commitment hashing
4. Hand-calculated trimmed mean, median, and small-sample fallback guards
5. Deterministic seeded synthetic update scenarios
6. Multi-round stateful temporal cosine memory & Non-IID specialist zero FPIR
"""

import sys
import os
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "math"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "delora-client"))

from models import ClientUpdate, validate_client_updates
from scoring import score_updates
from serialization import (
    canonicalize_adapter_tensors,
    compute_payload_hash,
    compute_commitment_hash,
    compute_reveal_hash,
)
from aggregator import coordinate_trimmed_mean, aggregate, ordinary_mean, coordinate_median
from temporal_memory import TemporalCosineMemory
from synthetic_updates import generate_scenario


def test_validation_rejects_fewer_than_two():
    """Verify validation strictly rejects fewer than 2 updates."""
    u1 = ClientUpdate("0x1", 1, "v1", np.array([1.0, 2.0], dtype=np.float32))
    with pytest.raises(ValueError, match="At least 2 client updates required"):
        validate_client_updates([u1])
    with pytest.raises(ValueError, match="At least 2 client updates required"):
        validate_client_updates([])


def test_validation_rejects_duplicate_clients():
    """Verify validation rejects duplicate client addresses."""
    u1 = ClientUpdate("0xAlice", 1, "v1", np.array([1.0, 2.0], dtype=np.float32))
    u2 = ClientUpdate("0xalice", 1, "v1", np.array([3.0, 4.0], dtype=np.float32))
    with pytest.raises(ValueError, match="Duplicate client ID"):
        validate_client_updates([u1, u2])


def test_validation_rejects_mixed_rounds_or_models():
    """Verify validation rejects mixed round IDs or mixed model versions."""
    u1 = ClientUpdate("0xAlice", 1, "v1", np.array([1.0, 2.0], dtype=np.float32))
    u2 = ClientUpdate("0xBob", 2, "v1", np.array([3.0, 4.0], dtype=np.float32))
    with pytest.raises(ValueError, match="Mixed round IDs"):
        validate_client_updates([u1, u2])

    u3 = ClientUpdate("0xCharlie", 1, "v2", np.array([3.0, 4.0], dtype=np.float32))
    with pytest.raises(ValueError, match="Mixed model versions"):
        validate_client_updates([u1, u3])


def test_validation_rejects_empty_or_mismatched_dimensions():
    """Verify validation rejects empty vectors or mismatched vector dimensions."""
    u1 = ClientUpdate("0xAlice", 1, "v1", np.array([1.0, 2.0], dtype=np.float32))
    u2 = ClientUpdate("0xBob", 1, "v1", np.array([], dtype=np.float32))
    with pytest.raises(ValueError, match="empty update vector"):
        validate_client_updates([u1, u2])

    u3 = ClientUpdate("0xCharlie", 1, "v1", np.array([1.0, 2.0, 3.0], dtype=np.float32))
    with pytest.raises(ValueError, match="Inconsistent vector dimensions"):
        validate_client_updates([u1, u3])


def test_validation_rejects_nan_and_inf():
    """Verify zero-trust rejection of NaN and Infinite values."""
    u1 = ClientUpdate("0xAlice", 1, "v1", np.array([1.0, np.nan], dtype=np.float32))
    u2 = ClientUpdate("0xBob", 1, "v1", np.array([1.0, 2.0], dtype=np.float32))
    with pytest.raises(ValueError, match="NaN"):
        validate_client_updates([u1, u2])

    u3 = ClientUpdate("0xAlice", 1, "v1", np.array([1.0, np.inf], dtype=np.float32))
    with pytest.raises(ValueError, match="Infinite"):
        validate_client_updates([u3, u2])


def test_score_updates_formula_and_audit_reason_alignment():
    """
    Verifies that score_updates calculation combines residual distance and radial distance,
    and the returned audit reason string accurately reports both components.
    """
    updates, _ = generate_scenario("coordinated_sybil", n_clients=10, sybil_fraction=0.30, seed=42)
    scores, tau_comb, lambda_1 = score_updates(updates)

    assert len(scores) == 10
    assert lambda_1 > 0.0
    assert tau_comb > 0.0

    for s in scores:
        # Check formula consistency: combined_score == residual_distance + radial_distance
        assert np.isclose(s.combined_score, s.residual_distance + s.radial_distance, atol=1e-5)
        # Check audit reason string contains residual, radial, and projection values
        assert "residual" in s.audit_reason
        assert "radial" in s.audit_reason
        assert "projection" in s.audit_reason
        if s.is_anomalous:
            assert "Flagged anomaly" in s.audit_reason
        else:
            assert "Benign update" in s.audit_reason


def test_hand_calculated_trimmed_mean():
    """
    Verifies hand-calculated values for trimmed mean and small-sample fallback.
    """
    # 5 clients, coordinate has values [-10.0, 1.0, 2.0, 3.0, 10.0]
    # With trim_fraction=0.20, k = floor(0.20 * 5) = 1
    # Trims top (10.0) and bottom (-10.0)
    # Remaining values: [1.0, 2.0, 3.0] -> mean = 2.0
    mat = np.array([
        [-10.0, 100.0],
        [  1.0,   2.0],
        [  2.0,   3.0],
        [  3.0,   4.0],
        [ 10.0, -50.0],
    ], dtype=np.float32)

    res = coordinate_trimmed_mean(mat, trim_fraction=0.20)
    assert np.isclose(res[0], 2.0)
    assert np.isclose(res[1], 3.0)

    # Ordinary mean vs median
    assert np.isclose(ordinary_mean(mat)[0], 1.2)
    assert np.isclose(coordinate_median(mat)[0], 2.0)

    # Small-sample guard (N=3): must not trim, returns exact mean
    small = np.array([[1.0], [2.0], [9.0]], dtype=np.float32)
    small_res = coordinate_trimmed_mean(small, trim_fraction=0.30)
    assert np.isclose(small_res[0], 4.0)


def test_canonical_serialization_and_keccak():
    """
    Verifies Float32 Little-Endian canonicalization and Keccak-256 hash generation.
    """
    dummy_tensors = {
        "v_proj.lora_B.weight": np.ones((8, 2), dtype=np.float32),
        "q_proj.lora_A.weight": np.zeros((2, 8), dtype=np.float32),
        "q_proj.lora_B.weight": np.full((8, 2), 2.0, dtype=np.float32),
        "v_proj.lora_A.weight": np.full((2, 8), 3.0, dtype=np.float32),
        "classifier.weight": np.zeros((4, 8), dtype=np.float32), # Non-attention layer (must be filtered out)
    }

    vec = canonicalize_adapter_tensors(dummy_tensors)
    # Total floats: 2*8 + 8*2 + 2*8 + 8*2 = 64 floats
    assert vec.size == 64
    assert vec.dtype == np.float32

    # Verify deterministic hash
    h1 = compute_payload_hash(vec)
    h2 = compute_payload_hash(vec)
    assert h1 == h2
    assert h1.startswith("0x")
    assert len(h1) == 66  # 0x + 64 hex chars

    # Verify commitment hash
    c_hash = compute_commitment_hash("0x70997970C51812dc3A010C7d01b50e0d17dc79C8", 1, "distilbert", h1, "salt_123")
    assert c_hash.startswith("0x")
    assert len(c_hash) == 66


def test_deterministic_synthetic_scenarios():
    """Verify seeded scenario generators produce deterministic, identical outputs."""
    u1, gt1 = generate_scenario("coordinated_sybil", n_clients=10, seed=12345)
    u2, gt2 = generate_scenario("coordinated_sybil", n_clients=10, seed=12345)
    u3, gt3 = generate_scenario("coordinated_sybil", n_clients=10, seed=54321)

    assert gt1 == gt2
    for a, b in zip(u1, u2):
        assert np.allclose(a.vector, b.vector)

    # Different seed produces different vectors
    assert not np.allclose(u1[0].vector, u3[0].vector)


def test_temporal_cosine_memory_protects_non_iid_specialists():
    """
    Simulates consecutive rounds where honest specialists fluctuate dynamically
    while Sybil bots maintain rigid collinearity.
    Verifies that honest specialists have low correlation (E[S_ij] << 0.70)
    and are not grouped into colluding clusters.
    """
    memory = TemporalCosineMemory(momentum_beta=0.25, collinear_tau=0.85)
    rng = np.random.default_rng(999)
    M = 500

    honest_base = rng.normal(0, 1, M).astype(np.float32)
    sybil_dir = rng.normal(0, 1, M).astype(np.float32)

    # Round 1, 2, 3
    for r in range(3):
        # Honest specialist rotates across batches
        h_vec = honest_base + rng.normal(0, 0.5, M).astype(np.float32)
        memory.update_history("0xhonest_0", h_vec)

        # 2 Sybils point in near-identical direction
        s1 = sybil_dir + rng.normal(0, 0.001, M).astype(np.float32)
        s2 = sybil_dir - rng.normal(0, 0.001, M).astype(np.float32)
        memory.update_history("0xsybil_1", s1)
        memory.update_history("0xsybil_2", s2)

    candidates = ["0xhonest_0", "0xsybil_1", "0xsybil_2"]
    flagged = memory.cluster_collusive_candidates(candidates)

    # Honest specialist must not be in collusive cluster
    assert "0xhonest_0" not in flagged
    assert "0xsybil_1" in flagged
    assert "0xsybil_2" in flagged
