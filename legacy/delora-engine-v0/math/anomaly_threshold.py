#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 3 — Dynamic Anomaly Threshold & Node Projection Scoring
File: delora-engine/math/anomaly_threshold.py

Implements:
1. Dynamic Cutoff via Median Absolute Deviation (MAD):
   tau_dyn = median(Lambda) + gamma * max(MAD(Lambda), epsilon)
   where gamma = 3.5, epsilon = 1e-6
2. Energy Concentration Ratio:
   Energy Ratio = lambda_1 / sum(Lambda) > tau_energy (where tau_energy = 0.35)
3. Node Projection Scoring on leading principal eigenvector u_1:
   Score_spectral(i) = |<V_c,i, V_c^T u_1>| or |<V_c,i, u_1>|^2
   Candidate malicious set:
   C_spectral = {i | Score(i) > median(Score) + 2.5 * MAD(Score)}
"""

from typing import Dict, List, Tuple
import numpy as np


def compute_mad(arr: np.ndarray) -> float:
    """Computes Median Absolute Deviation (MAD)."""
    med = np.median(arr)
    return float(np.median(np.abs(arr - med)))


def compute_dynamic_cutoff(
    singular_values: np.ndarray,
    gamma: float = 3.5,
    epsilon: float = 1e-6,
    energy_tau: float = 0.35,
) -> Tuple[float, float, bool]:
    """
    Computes dynamic cutoff threshold and evaluates dominant eigenvalue spike.

    Args:
        singular_values: (n,) ordered eigenvalues from covariance SVD.
        gamma: Anomaly confidence multiplier (default 3.5).
        epsilon: Numerical underflow guard (default 1e-6).
        energy_tau: Acute cutoff threshold for energy ratio (default 0.35).

    Returns:
        tau_dyn: Dynamic outlier threshold.
        energy_ratio: Ratio of dominant eigenvalue energy to total spectrum energy.
        is_spike: True if lambda_1 > tau_dyn and energy_ratio exceeds uniform baseline floor (1.5/n),
                  or if energy_ratio >= energy_tau.
    """
    n = len(singular_values)
    median_eig = float(np.median(singular_values))
    mad_eig = compute_mad(singular_values)
    tau_dyn = float(median_eig + gamma * max(mad_eig, epsilon))

    dominant_eig = float(singular_values[0])
    total_energy = float(np.sum(singular_values)) + 1e-12
    energy_ratio = float(dominant_eig / total_energy)

    uniform_energy = 1.5 / n if n > 0 else 0.0
    is_spike = bool(
        (dominant_eig > tau_dyn and energy_ratio >= uniform_energy)
        or (energy_ratio >= energy_tau)
    )
    return tau_dyn, energy_ratio, is_spike


def compute_client_projection_scores(
    U: np.ndarray,
) -> np.ndarray:
    """
    Computes spectral projection scores for all clients along dominant axis:
        Score(i) = |U[i, 0]|^2
    """
    return np.square(np.abs(U[:, 0]))


def isolate_spectral_candidates(
    client_scores: np.ndarray,
    is_spectral_spike: bool,
    mad_multiplier: float = 2.5,
) -> List[int]:
    """
    Identifies candidate malicious node indices based on projection score distribution.

    Args:
        client_scores: (n,) array of client projection scores.
        is_spectral_spike: Boolean indicator from dynamic cutoff test.
        mad_multiplier: Multiplier for projection score MAD (default 2.5).

    Returns:
        candidate_indices: List of node row indices marked as candidate malicious.
    """
    if not is_spectral_spike:
        return []

    cand_median = float(np.median(client_scores))
    cand_mad = compute_mad(client_scores)
    score_cutoff = float(cand_median + mad_multiplier * max(cand_mad, 1e-6))

    candidate_indices = [
        int(i) for i in range(len(client_scores))
        if client_scores[i] > score_cutoff
    ]
    return candidate_indices
