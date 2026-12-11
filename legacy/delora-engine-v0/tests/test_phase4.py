#!/usr/bin/env python3
"""
Unit tests for DeLoRA-Shield Phase 4 — Temporal Memory & Sybil Graph Clustering
File: delora-engine/tests/test_phase4.py
"""

import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "math"))

from temporal_memory import TemporalMemoryTracker
from aggregator import coordinate_trimmed_mean
from core_defense import DeLoRAShieldFirewall, NormalizedClientPayload


def test_temporal_momentum_decay():
    """Verify exponential moving average trajectory updates."""
    tracker = TemporalMemoryTracker(momentum_beta=0.25)
    cid = "0xnode1"
    v1 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    v2 = np.array([0.0, 1.0, 0.0], dtype=np.float32)

    h1 = tracker.update_history(cid, v1)
    assert np.allclose(h1, v1)

    h2 = tracker.update_history(cid, v2)
    expected = 0.75 * v1 + 0.25 * v2
    assert np.allclose(h2, expected)


def test_collusion_graph_clustering():
    """Verify Sybil graph clusterer isolates colluding cliques of size >= 2."""
    tracker = TemporalMemoryTracker(momentum_beta=0.25, collinear_tau=0.85)

    # 3 Sybil nodes pointing in same direction
    sybil_dir = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    tracker.update_history("sybil_1", sybil_dir + np.array([0.0, 0.01, 0.0], dtype=np.float32))
    tracker.update_history("sybil_2", sybil_dir - np.array([0.0, 0.01, 0.0], dtype=np.float32))
    tracker.update_history("sybil_3", sybil_dir)

    # 1 Honest diverse specialist pointing in perpendicular direction
    tracker.update_history("honest_spec", np.array([0.0, 1.0, 0.0], dtype=np.float32))

    candidates = ["sybil_1", "sybil_2", "sybil_3", "honest_spec"]
    confirmed = tracker.cluster_collusive_candidates(candidates)

    assert "honest_spec" not in confirmed
    assert "sybil_1" in confirmed
    assert "sybil_2" in confirmed
    assert "sybil_3" in confirmed


def test_coordinate_trimmed_mean_guard():
    """Verify coordinate trimmed mean trims extreme values and respects small-sample guard."""
    # N=10, 1 extreme outlier
    matrix = np.ones((10, 5), dtype=np.float32)
    matrix[0, :] = 100.0  # Outlier
    matrix[1, :] = -100.0 # Outlier

    agg = coordinate_trimmed_mean(matrix, trim_fraction=0.10)
    assert np.allclose(agg, 1.0)

    # Small sample fallback (N=3)
    small_mat = np.array([[1.0], [2.0], [3.0]], dtype=np.float32)
    agg_small = coordinate_trimmed_mean(small_mat, trim_fraction=0.10)
    assert np.allclose(agg_small, [2.0])


def test_non_iid_specialist_zero_fpir():
    """
    Simulate consecutive rounds with non-IID specialists and collusive Sybils.
    Verifies that honest domain specialists never get falsely flagged (FPIR = 0.0%).
    """
    firewall = DeLoRAShieldFirewall(momentum_beta=0.25, collinear_tau=0.85, gamma=3.5)
    rng = np.random.default_rng(777)
    M = 2000

    # 5 honest non-IID specialists with dynamic, fluctuating trajectories
    honest_bases = [rng.normal(0, 1, M).astype(np.float32) for _ in range(5)]
    for b in honest_bases:
        b /= np.linalg.norm(b)

    # 4 Sybil bots with fixed backdoor trajectory across rounds
    sybil_fixed_dir = rng.normal(0, 1, M).astype(np.float32)
    sybil_fixed_dir /= np.linalg.norm(sybil_fixed_dir)

    # Simulate 3 rounds
    for round_id in range(3):
        payloads = []
        # Honest specialists cycle through local batches (fluctuating gradient updates)
        for i in range(5):
            fluctuation = rng.normal(0, 0.5, M).astype(np.float32)
            v = honest_bases[i] + fluctuation
            v /= np.linalg.norm(v)
            payloads.append(NormalizedClientPayload(client_address=f"honest_{i}", round_id=round_id, vector=v))

        # Sybils maintain rigid collinearity toward backdoor target
        for j in range(4):
            v_sybil = sybil_fixed_dir + rng.normal(0, 0.002, M).astype(np.float32)
            v_sybil /= np.linalg.norm(v_sybil)
            payloads.append(NormalizedClientPayload(client_address=f"sybil_{j}", round_id=round_id, vector=v_sybil))

        decision = firewall.inspect_and_aggregate(payloads)

        # Honest specialists must NEVER be in malicious set
        for i in range(5):
            assert f"honest_{i}" not in decision.malicious_clients, f"Honest specialist honest_{i} false positive in round {round_id}!"
            assert f"honest_{i}" in decision.accepted_clients

        if decision.is_spectral_spike:
            for j in range(4):
                assert f"sybil_{j}" in decision.malicious_clients
