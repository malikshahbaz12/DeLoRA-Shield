"""
DeLoRA-Shield Tier 3: Spectral & Spatial Anomaly Scoring Engine
File: delora-engine/scoring.py

Calculates orthogonal residual distance, radial distance, principal eigenvector projection score,
and unified combined score.
Ensures exact alignment between:
1. Mathematical calculation formula
2. Function docstrings
3. Returned human-readable audit reason string
"""

from typing import List, Dict, Tuple
import numpy as np
from scipy import linalg

from models import ClientUpdate, AnomalyScore, validate_client_updates


def compute_spectral_decomposition(
    V: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Computes sample covariance and SVD on centered unit-normalized vectors:
        V_norm[i] = V[i] / ||V[i]||_2
        V_c = V_norm - mean(V_norm, axis=0)
        Sigma = (1/n) * V_c * V_c^T in R^(n x n)
        Sigma = U * Lambda * U^T

    Returns:
        U: (n, n) orthogonal eigenvector basis
        Lambda: (n,) ordered singular values (eigenvalues)
        V_c: (n, M) centered update matrix
        V_norm: (n, M) unit-normalized matrix
    """
    n, M = V.shape
    norms = np.linalg.norm(V, axis=1, keepdims=True)
    norms[norms == 0] = 1e-12
    V_norm = V / norms

    center = np.mean(V_norm, axis=0, keepdims=True)
    V_c = V_norm - center

    Sigma = (1.0 / n) * np.dot(V_c, V_c.T)
    U, Lambda, _ = linalg.svd(Sigma, full_matrices=False)
    return U, Lambda, V_c, V_norm


def compute_mad_threshold(values: np.ndarray, multiplier: float = 3.0) -> Tuple[float, float, float]:
    """
    Calculates dynamic outlier threshold using Median Absolute Deviation (MAD):
        tau = median(values) + multiplier * MAD(values)
        where MAD(values) = median(|values - median(values)|)

    Returns:
        (tau, median, mad)
    """
    med = float(np.median(values))
    deviations = np.abs(values - med)
    mad = float(np.median(deviations))
    threshold = float(med + multiplier * max(mad, 1e-6))
    return threshold, med, mad


def score_updates(
    updates: List[ClientUpdate],
    subspace_rank: int = 1,
    mad_multiplier: float = 3.0,
) -> Tuple[List[AnomalyScore], float, float]:
    """
    Inspects client parameter updates using combined orthogonal residual distance,
    radial distance, and principal eigenvector projection.

    Mathematical Scoring Formulation:
        1. Orthogonal Residual Distance:
           residual_distance(i) = ||v_c,i - proj_subspace(v_c,i)||_2
           where proj_subspace projects v_c,i onto the top rank-k eigenspace.
        2. Radial Distance:
           radial_distance(i) = |||v_i||_2 - median_norm| / median_norm
           measures norm inflation or deflation relative to the population median norm.
        3. Combined Anomaly Score:
           combined_score(i) = residual_distance(i) + radial_distance(i)
           unifies spatial direction deviation and magnitude deviation into a single metric.
        4. Principal Eigenvector Projection Score:
           projection_score(i) = |<v_c,i, u_1>|^2 = |U[i, 0]|^2
           isolates alignment along the dominant collaborative poisoning axis.

    Decision Boundary & Audit Reason:
        The dynamic cutoff threshold is computed on the combined scores using:
        tau_combined = median(combined_scores) + mad_multiplier * MAD(combined_scores)

        A client is flagged if:
        combined_score(i) > tau_combined OR projection_score(i) > tau_proj

        The returned audit_reason explicitly reports all components (combined score,
        residual distance, radial distance, and projection score) matching the formula.

    Returns:
        scores: List[AnomalyScore] with verified audit reason strings
        tau_combined: Dynamic cutoff threshold on combined scores
        dominant_eigenvalue: Leading singular value lambda_1
    """
    validate_client_updates(updates)

    n = len(updates)
    M = updates[0].vector.size
    V_raw = np.array([u.vector.astype(np.float32).flatten() for u in updates], dtype=np.float32)

    # Raw norms and median norm for radial distance calculation
    raw_norms = np.linalg.norm(V_raw, axis=1)
    median_norm = float(np.median(raw_norms)) + 1e-12

    # SVD decomposition
    U, Lambda, V_c, V_norm = compute_spectral_decomposition(V_raw)
    dominant_eigenvalue = float(Lambda[0])

    # 1. Principal Eigenvector Projection Score
    # Score_proj(i) = |U[i, 0]|^2
    proj_scores = np.square(np.abs(U[:, 0]))

    # 2. Orthogonal Residual Distance to top-k subspace
    k = min(subspace_rank, n - 1, 3)
    U_k = U[:, :k]  # (n, k)
    # Coordinate projection: W_k = V_c.T @ U_k @ diag(1/sqrt(n * Lambda_k))
    # Subspace reconstruction of row i in sample space:
    subspace_reconstruction = np.dot(U_k, np.dot(U_k.T, V_c))
    residual_vectors = V_c - subspace_reconstruction
    residual_distances = np.linalg.norm(residual_vectors, axis=1)

    # 3. Radial Distance
    radial_distances = np.abs(raw_norms - median_norm) / median_norm

    # 4. Combined Anomaly Score: residual_distance + radial_distance
    combined_scores = residual_distances + radial_distances

    # Compute dynamic MAD threshold on combined scores
    tau_combined, med_comb, mad_comb = compute_mad_threshold(combined_scores, multiplier=mad_multiplier)

    # Compute dynamic MAD threshold on projection scores
    tau_proj, med_proj, mad_proj = compute_mad_threshold(proj_scores, multiplier=2.5)

    anomaly_scores: List[AnomalyScore] = []
    for i, u in enumerate(updates):
        c_score = float(combined_scores[i])
        res_dist = float(residual_distances[i])
        rad_dist = float(radial_distances[i])
        p_score = float(proj_scores[i])

        is_anom = bool(c_score > tau_combined or p_score > tau_proj)

        if is_anom:
            reasons = []
            if c_score > tau_combined:
                reasons.append(
                    f"combined score ({c_score:.4f} = residual {res_dist:.4f} + radial {rad_dist:.4f}) exceeded dynamic cutoff {tau_combined:.4f}"
                )
            if p_score > tau_proj:
                reasons.append(
                    f"projection spike ({p_score:.4f}) exceeded projection cutoff {tau_proj:.4f}"
                )
            audit_reason = (
                f"Flagged anomaly: {'; '.join(reasons)} "
                f"[residual: {res_dist:.4f}, radial: {rad_dist:.4f}, combined: {c_score:.4f}, projection: {p_score:.4f}]"
            )
        else:
            audit_reason = (
                f"Benign update: combined score {c_score:.4f} (residual: {res_dist:.4f}, radial: {rad_dist:.4f}) "
                f"within dynamic cutoff {tau_combined:.4f}, projection: {p_score:.4f} <= {tau_proj:.4f}"
            )

        anomaly_scores.append(
            AnomalyScore(
                client_id=u.client_id,
                projection_score=p_score,
                residual_distance=res_dist,
                radial_distance=rad_dist,
                combined_score=c_score,
                temporal_collinearity=0.0,
                is_anomalous=is_anom,
                audit_reason=audit_reason,
            )
        )

    return anomaly_scores, tau_combined, dominant_eigenvalue
