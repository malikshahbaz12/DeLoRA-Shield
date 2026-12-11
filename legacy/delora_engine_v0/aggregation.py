from typing import Tuple
import numpy as np


def robust_aggregate(
    matrix: np.ndarray,
    mode: str = "trimmed_mean",
    trim_count: int = 1,
) -> Tuple[np.ndarray, str, int]:
    """
    Improvement 5: Coordinate-wise trimmed mean with explicit small-sample guards.
    Guarantees at least 1 client remains per coordinate and falls back cleanly
    when active client count N <= 3.
    """
    arr = np.asarray(matrix, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] == 0:
        raise ValueError("Aggregation requires a non-empty 2D matrix of shape (n, M).")
    if trim_count < 0:
        raise ValueError("trim_count must be non-negative.")

    n_clients = arr.shape[0]

    if mode == "mean":
        return np.mean(arr, axis=0).astype(np.float32), "mean", 0
    if mode == "median":
        return np.median(arr, axis=0).astype(np.float32), "median", 0
    if mode != "trimmed_mean":
        raise ValueError(f"Unsupported aggregation mode: {mode}")

    # Small-sample guard: if N <= 3 or 2 * trim_count >= N, clamp trim count
    if n_clients <= 3 or trim_count == 0:
        effective_trim = 0
        fallback_rule = "mean_small_sample_fallback" if n_clients <= 3 and trim_count > 0 else "mean"
        return np.mean(arr, axis=0).astype(np.float32), fallback_rule, effective_trim

    max_safe_trim = (n_clients - 1) // 2
    effective_trim = min(trim_count, max_safe_trim)

    sorted_coords = np.sort(arr, axis=0)
    trimmed_slice = sorted_coords[effective_trim : n_clients - effective_trim, :]
    aggregated = np.mean(trimmed_slice, axis=0).astype(np.float32)

    return aggregated, "trimmed_mean", effective_trim
