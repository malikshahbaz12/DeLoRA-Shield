#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 3 — SVD Spectral Decomposition Engine
File: delora-engine/math/svd_engine.py

Constructs centered covariance matrices over normalized LoRA update vectors
and performs Singular Value Decomposition (SVD) using scipy.linalg.svd.
"""

from typing import Dict, List, Tuple
import numpy as np
from scipy import linalg


def assemble_client_matrix(
    client_vectors: Dict[str, np.ndarray]
) -> Tuple[List[str], np.ndarray]:
    """
    Assembles client weight vectors into a unit-normalized matrix V.

    Args:
        client_vectors: Mapping from client address/ID to 1D flat Float32 vector.

    Returns:
        ordered_ids: List of client IDs corresponding to matrix rows.
        V: (n, M) array where row i is unit-normalized vector for client i.
    """
    ordered_ids = sorted(list(client_vectors.keys()))
    n = len(ordered_ids)
    if n == 0:
        raise ValueError("Cannot assemble client matrix from empty client vectors")

    M = client_vectors[ordered_ids[0]].shape[0]
    V = np.empty((n, M), dtype=np.float32)

    for i, cid in enumerate(ordered_ids):
        vec = client_vectors[cid]
        norm = float(np.linalg.norm(vec))
        V[i] = vec / (norm + 1e-12)

    return ordered_ids, V


def compute_covariance_svd(
    V: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Computes median-centered empirical sample covariance matrix and its SVD:
        V_c = V - 1 * mu_tilde^T, where mu_tilde = median(V, axis=0)
        Sigma = (1 / n) * V_c * V_c^T in R^(n x n)
        Sigma = U * Lambda * U^T

    Args:
        V: (n, M) unit-normalized update matrix.

    Returns:
        U: (n, n) orthogonal eigenvector basis.
        Lambda: (n,) ordered singular values / eigenvalues (lambda_1 >= ... >= lambda_n >= 0).
        Sigma: (n, n) empirical sample covariance matrix.
        V_c: (n, M) centered update matrix.
    """
    n, M = V.shape
    if n < 3:
        raise ValueError(f"SVD covariance requires at least 3 clients, got {n}")

    # 1. Centering (Empirical sample covariance centering)
    center_vec = np.mean(V, axis=0)
    V_c = V - center_vec

    # 2. Covariance Matrix in sample space R^(n x n)
    Sigma = (1.0 / n) * np.dot(V_c, V_c.T)

    # 3. SVD Decomposition
    U, Lambda, _ = linalg.svd(Sigma, full_matrices=False)

    return U, Lambda, Sigma, V_c
