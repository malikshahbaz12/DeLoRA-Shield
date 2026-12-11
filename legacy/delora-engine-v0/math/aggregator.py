"""
DeLoRA-Shield Tier 3: Byzantine-Robust Aggregation Engine
File: delora-engine/math/aggregator.py

Supports:
1. Ordinary Mean (FedAvg baseline)
2. Coordinate-Wise Median
3. Coordinate-Wise Trimmed Mean with explicit small-sample guard:
   Guarantees that trimming leaves at least 1 client per coordinate
   (if num_clients - 2*k < 1 or num_clients <= 3, reverts safely to arithmetic mean).
"""

from typing import Dict, List, Optional
import numpy as np


def ordinary_mean(matrix: np.ndarray) -> np.ndarray:
    """Computes arithmetic mean across clients (FedAvg baseline)."""
    if matrix.shape[0] == 0:
        raise ValueError("Cannot aggregate empty client matrix")
    return np.mean(matrix, axis=0, dtype=np.float32)


def coordinate_median(matrix: np.ndarray) -> np.ndarray:
    """Computes coordinate-wise median across clients."""
    if matrix.shape[0] == 0:
        raise ValueError("Cannot aggregate empty client matrix")
    return np.median(matrix, axis=0).astype(np.float32)


def coordinate_trimmed_mean(
    matrix: np.ndarray,
    trim_fraction: float = 0.10,
) -> np.ndarray:
    """
    Computes coordinate-wise trimmed mean along axis 0.

    Small-Sample Guard:
    - Calculates k = floor(trim_fraction * num_clients).
    - If num_clients - 2*k < 1, k == 0, or num_clients <= 3, reverts safely
      to ordinary coordinate-wise mean to guarantee at least 1 client per coordinate.
    """
    num_clients, coords = matrix.shape
    if num_clients == 0:
        raise ValueError("Cannot aggregate empty client matrix")

    k = int(np.floor(trim_fraction * num_clients))

    # Small-sample guard
    if num_clients - 2 * k < 1 or k == 0 or num_clients <= 3:
        return np.mean(matrix, axis=0, dtype=np.float32)

    sorted_matrix = np.sort(matrix, axis=0)
    trimmed = sorted_matrix[k : num_clients - k, :]
    return np.mean(trimmed, axis=0, dtype=np.float32)


def aggregate(
    matrix: np.ndarray,
    method: str = "trimmed_mean",
    trim_fraction: float = 0.10,
) -> np.ndarray:
    """
    Unified aggregator supporting 'mean', 'median', and 'trimmed_mean'.
    """
    method_lower = method.lower().strip()
    if method_lower in ["mean", "fedavg", "average"]:
        return ordinary_mean(matrix)
    elif method_lower in ["median", "coordinate_median"]:
        return coordinate_median(matrix)
    elif method_lower in ["trimmed_mean", "trimmed", "delora"]:
        return coordinate_trimmed_mean(matrix, trim_fraction=trim_fraction)
    else:
        raise ValueError(f"Unknown aggregation method: '{method}'. Supported: 'mean', 'median', 'trimmed_mean'")


def aggregate_accepted_updates(
    client_vectors: Dict[str, np.ndarray],
    accepted_client_ids: List[str],
    method: str = "trimmed_mean",
    trim_fraction: float = 0.10,
) -> np.ndarray:
    """
    Extracts updates of accepted clients and aggregates them using the specified method.
    """
    if not accepted_client_ids:
        raise ValueError("Cannot aggregate empty set of accepted clients")

    clean_matrix = np.array([client_vectors[cid] for cid in accepted_client_ids], dtype=np.float32)
    return aggregate(clean_matrix, method=method, trim_fraction=trim_fraction)
