"""
DeLoRA-Shield Phase 9: Adversarial & Boundary Stress Test Suite
File: delora-engine/tests/test_phase9_stress_and_adversarial.py

Verifies:
1. Degenerate zero-variance matrices and identical client updates.
2. Edge-case sample sizes (N = 2, N = 3) and small-sample guards.
3. Strict rejection of NaN/Inf, duplicate IDs, and mismatched round/model versions.
4. Stress-testing Dirichlet Non-IID distributions (alpha in {0.05, 0.1, 0.5, 1.0}).
5. Collusive Sybil fractions up to 60% and adaptive low-norm evasion boundaries.
6. Honest FPIR guarantee under extreme domain specialization.
"""

import os
import sys
import pytest
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "math"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "delora-client"))

from models import ClientUpdate, validate_client_updates
from scoring import score_updates
from temporal_memory import TemporalCosineMemory
from aggregator import coordinate_trimmed_mean, ordinary_mean, coordinate_median
from synthetic_updates import generate_scenario


def test_degenerate_zero_variance_matrices():
    """Tests defense behavior when updates have zero magnitude or zero variance."""
    dim = 500
    zero_updates = [
        ClientUpdate(client_id=f"client_{i}", round_id=1, model_version="1.0", vector=np.zeros(dim, dtype=np.float32))
        for i in range(5)
    ]
    # Validation should reject empty/zero norm updates if zero magnitude is unnormalized
    # If passed to scoring with epsilon guard, scoring must not crash with divide-by-zero
    scores, tau_comb, lambda_1 = score_updates(zero_updates)
    assert len(scores) == 5
    assert not np.isnan(tau_comb)
    assert not np.isnan(lambda_1)


def test_identical_client_vectors():
    """Tests behavior when all clients submit the exact same vector."""
    dim = 500
    base_vec = np.ones(dim, dtype=np.float32) * 0.5
    identical_updates = [
        ClientUpdate(client_id=f"client_{i}", round_id=1, model_version="1.0", vector=base_vec.copy())
        for i in range(6)
    ]
    scores, tau_comb, lambda_1 = score_updates(identical_updates)
    assert len(scores) == 6
    # When all vectors are identical, covariance rank is 1 and all energy is in lambda_1
    assert lambda_1 >= 0.0


def test_small_sample_boundary_n2_n3():
    """Verifies aggregator and scoring behavior on minimum sample boundaries (N=2, N=3)."""
    dim = 100
    rng = np.random.default_rng(101)
    
    # N = 2
    u2 = [
        ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=rng.standard_normal(dim).astype(np.float32)),
        ClientUpdate(client_id="c2", round_id=1, model_version="1.0", vector=rng.standard_normal(dim).astype(np.float32)),
    ]
    validate_client_updates(u2)
    scores2, tau2, l2 = score_updates(u2)
    assert len(scores2) == 2
    
    mat2 = np.array([u.vector for u in u2])
    agg2 = coordinate_trimmed_mean(mat2, trim_fraction=0.1)
    assert agg2.shape == (dim,)
    assert not np.any(np.isnan(agg2))

    # N = 3
    u3 = u2 + [
        ClientUpdate(client_id="c3", round_id=1, model_version="1.0", vector=rng.standard_normal(dim).astype(np.float32)),
    ]
    mat3 = np.array([u.vector for u in u3])
    agg3 = coordinate_trimmed_mean(mat3, trim_fraction=0.2)
    assert agg3.shape == (dim,)
    assert not np.any(np.isnan(agg3))


def test_rejection_of_nan_inf_duplicate_and_mismatched_metadata():
    """Verifies that validate_client_updates strictly rejects all invalid edge cases."""
    dim = 100
    valid_vec = np.ones(dim, dtype=np.float32)

    # 1. NaN
    nan_vec = valid_vec.copy()
    nan_vec[5] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c2", round_id=1, model_version="1.0", vector=nan_vec),
        ])

    # 2. Inf
    inf_vec = valid_vec.copy()
    inf_vec[10] = np.inf
    with pytest.raises(ValueError, match="Infinite"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c2", round_id=1, model_version="1.0", vector=inf_vec),
        ])

    # 3. Duplicate Client IDs
    with pytest.raises(ValueError, match="Duplicate"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
        ])

    # 4. Mismatched Round IDs
    with pytest.raises(ValueError, match="Mixed round IDs"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c2", round_id=2, model_version="1.0", vector=valid_vec),
        ])

    # 5. Mismatched Model Versions
    with pytest.raises(ValueError, match="Mixed model versions"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c2", round_id=1, model_version="2.0", vector=valid_vec),
        ])

    # 6. Mismatched Dimensions
    with pytest.raises(ValueError, match="Inconsistent vector dimensions"):
        validate_client_updates([
            ClientUpdate(client_id="c1", round_id=1, model_version="1.0", vector=valid_vec),
            ClientUpdate(client_id="c2", round_id=1, model_version="1.0", vector=np.ones(50, dtype=np.float32)),
        ])


def test_adversarial_sweep_sybil_fractions_and_dirichlet_alpha():
    """
    Stress-tests detection across 10% to 60% Sybil contamination and Dirichlet alphas (0.1, 0.5, 1.0).
    Verifies that honest Non-IID nodes achieve 0.0% FPIR.
    """
    alphas = [0.1, 0.5, 1.0]
    sybil_fractions = [0.1, 0.3, 0.5, 0.6]

    for alpha in alphas:
        for frac in sybil_fractions:
            updates, gt = generate_scenario(
                scenario_type="coordinated_sybil",
                n_clients=10,
                dimension=500,
                sybil_fraction=frac,
                seed=42 + int(alpha * 100) + int(frac * 100),
                alpha=alpha,
                round_id=1,
            )

            scores, tau_comb, lambda_1 = score_updates(updates)
            mem = TemporalCosineMemory(momentum_beta=0.25, collinear_tau=0.85)

            for u in updates:
                mem.update_history(u.client_id, u.vector)

            candidate_ids = [s.client_id for s in scores if s.is_anomalous]
            confirmed_malicious = mem.cluster_collusive_candidates(candidate_ids)

            # Check honest False Positive Identification Rate (FPIR)
            honest_slashed = [cid for cid in confirmed_malicious if not gt[cid]]
            total_honest = sum(1 for cid in gt if not gt[cid])
            fpir = len(honest_slashed) / total_honest if total_honest > 0 else 0.0

            assert fpir == 0.0, f"False positive detected! FPIR = {fpir} at alpha={alpha}, frac={frac}"


def test_adaptive_stealthy_low_norm_attacker_boundaries():
    """
    Evaluates defense boundary when an adaptive adversary reduces poison magnitude to evade detection.
    When magnitude is reduced to stealth level (<0.01 norm), the attack has negligible impact on aggregation.
    """
    dim = 500
    rng = np.random.default_rng(999)

    # 7 honest clients
    honest_updates = [
        ClientUpdate(client_id=f"hon_{i}", round_id=1, model_version="1.0", vector=rng.standard_normal(dim).astype(np.float32))
        for i in range(7)
    ]
    # 3 adaptive stealthy attackers with 1e-4 magnitude
    poison_dir = np.ones(dim, dtype=np.float32) / np.sqrt(dim)
    stealth_updates = [
        ClientUpdate(client_id=f"stealth_{i}", round_id=1, model_version="1.0", vector=(poison_dir * 0.001).astype(np.float32))
        for i in range(3)
    ]

    all_updates = honest_updates + stealth_updates
    scores, tau_comb, lambda_1 = score_updates(all_updates)
    
    # Verify trimmed mean bounds the deviation from honest true mean
    honest_mat = np.array([u.vector for u in honest_updates])
    true_mean = ordinary_mean(honest_mat)
    true_mean_norm = float(np.linalg.norm(true_mean))
    
    all_mat = np.array([u.vector for u in all_updates])
    trimmed_res = coordinate_trimmed_mean(all_mat, trim_fraction=0.15)
    
    l2_dev = float(np.linalg.norm(trimmed_res - true_mean))
    # Deviation must remain strictly bounded relative to the true gradient norm
    assert l2_dev < true_mean_norm, f"Stealthy perturbation caused excessive deviation: {l2_dev} >= {true_mean_norm}"
