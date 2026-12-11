#!/usr/bin/env python3
"""
Unit tests for DeLoRA-Shield Phase 3 — Spectral SVD Defense Core
File: delora-engine/tests/test_phase3.py
"""

import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "math"))

from svd_engine import assemble_client_matrix, compute_covariance_svd
from anomaly_threshold import (
    compute_dynamic_cutoff,
    compute_client_projection_scores,
    isolate_spectral_candidates,
)
from core_defense import DeLoRAShieldFirewall, NormalizedClientPayload


def test_svd_covariance_decomposition():
    """Verify covariance construction and SVD shapes."""
    n, M = 10, 1000
    rng = np.random.default_rng(42)
    client_vectors = {f"client_{i}": rng.normal(0, 1, M).astype(np.float32) for i in range(n)}

    ordered_ids, V = assemble_client_matrix(client_vectors)
    assert len(ordered_ids) == n
    assert V.shape == (n, M)

    U, Lambda, Sigma, V_c = compute_covariance_svd(V)
    assert U.shape == (n, n)
    assert Lambda.shape == (n,)
    assert Sigma.shape == (n, n)
    # Eigenvalues must be monotonically decreasing
    assert np.all(np.diff(Lambda) <= 1e-5)


def test_synthetic_planted_anomaly_detected():
    """Verify low-rank collusive anomaly generates dominant spectral spike."""
    n_honest = 15
    n_sybil = 10
    M = 2000
    rng = np.random.default_rng(123)

    # Honest specialists: diverse random directions
    honest_vecs = [rng.normal(0, 1, M).astype(np.float32) for _ in range(n_honest)]

    # Sybil colluders: aligned along a single poisoned subspace direction (high collinearity)
    poison_direction = rng.normal(0, 1, M).astype(np.float32)
    poison_direction /= np.linalg.norm(poison_direction)
    sybil_vecs = [
        (poison_direction + rng.normal(0, 0.002, M).astype(np.float32))
        for _ in range(n_sybil)
    ]

    all_vecs = honest_vecs + sybil_vecs
    payloads = [
        NormalizedClientPayload(client_address=f"node_{i}", round_id=1, vector=all_vecs[i])
        for i in range(len(all_vecs))
    ]

    firewall = DeLoRAShieldFirewall(gamma=3.5, energy_tau=0.35)
    decision = firewall.inspect_and_aggregate(payloads)

    # Must detect spectral spike and flag sybils
    assert decision.is_spectral_spike is True
    assert decision.dominant_eigenvalue > decision.dynamic_threshold
    assert len(decision.malicious_clients) == n_sybil
    for i in range(n_honest, n_honest + n_sybil):
        assert f"node_{i}" in decision.malicious_clients


def test_all_honest_clean_batch():
    """Verify all-honest diverse batch produces 0 false positives."""
    n_honest = 12
    M = 1500
    rng = np.random.default_rng(456)

    payloads = [
        NormalizedClientPayload(
            client_address=f"honest_{i}",
            round_id=1,
            vector=rng.normal(0, 1, M).astype(np.float32),
        )
        for i in range(n_honest)
    ]

    firewall = DeLoRAShieldFirewall(gamma=3.5, energy_tau=0.35)
    decision = firewall.inspect_and_aggregate(payloads)

    assert len(decision.malicious_clients) == 0
    assert len(decision.accepted_clients) == n_honest
