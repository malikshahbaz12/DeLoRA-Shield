from typing import Sequence, Tuple
import numpy as np
from scipy import linalg
from .models import ClientUpdate


def canonicalize_lora_pair(
    matrix_a: np.ndarray,
    matrix_b: np.ndarray,
    eps: float = 1e-12,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Improvement 1: Resolves LoRA A/B scale and basis-rotation non-uniqueness.
    Given A in R^{r x d_in} and B in R^{d_out x r} where dW = B @ A,
    returns balanced canonical factors (A_canon, B_canon, flattened_vector)
    such that B_canon @ A_canon == B @ A and ||B_canon||_F == ||A_canon||_F.
    """
    a_arr = np.asarray(matrix_a, dtype=np.float64)
    b_arr = np.asarray(matrix_b, dtype=np.float64)

    if a_arr.ndim != 2 or b_arr.ndim != 2:
        raise ValueError("LoRA factors A and B must be 2D matrices.")
    if b_arr.shape[1] != a_arr.shape[0]:
        raise ValueError(
            f"Incompatible LoRA rank dimensions: B is {b_arr.shape}, A is {a_arr.shape}."
        )
    if not (np.all(np.isfinite(a_arr)) and np.all(np.isfinite(b_arr))):
        raise ValueError("LoRA matrices contain NaN or Inf values.")

    # Thin QR decompositions: B = Q_B R_B, A^T = Q_A R_A
    q_b, r_b = linalg.qr(b_arr, mode="economic")
    q_a, r_a = linalg.qr(a_arr.T, mode="economic")

    # Small r x r core SVD
    core = r_b @ r_a.T
    u_r, s_r, vt_r = linalg.svd(core, full_matrices=False)

    # Deterministic sign fixing on singular vectors to eliminate sign-flip ambiguity
    for k in range(u_r.shape[1]):
        col = u_r[:, k]
        max_idx = int(np.argmax(np.abs(col)))
        if col[max_idx] < 0:
            u_r[:, k] *= -1.0
            vt_r[k, :] *= -1.0

    sqrt_s = np.sqrt(np.maximum(s_r, 0.0))
    b_canon = (q_b @ (u_r * sqrt_s[None, :])).astype(np.float32)
    a_canon = ((sqrt_s[:, None] * vt_r) @ q_a.T).astype(np.float32)

    flat_vec = np.concatenate([a_canon.ravel(), b_canon.ravel()]).astype(np.float32)
    if np.linalg.norm(flat_vec) < eps:
        flat_vec = np.zeros_like(flat_vec, dtype=np.float32)

    return a_canon, b_canon, flat_vec


def validate_client_updates(updates: Sequence[ClientUpdate]) -> np.ndarray:
    """
    Validates update batch metadata and stacks vectors into an (n, M) float64 matrix.
    Rejects < 2 updates, duplicate IDs, mixed rounds/versions, mismatched shapes, and NaN/Inf.
    """
    if len(updates) < 2:
        raise ValueError("At least 2 client updates are required for round analysis.")

    seen_ids = set()
    ref_round = updates[0].round_id
    ref_version = updates[0].model_version
    vectors = []

    for u in updates:
        if not u.client_id or not u.client_id.strip():
            raise ValueError("Client ID cannot be empty.")
        if u.client_id in seen_ids:
            raise ValueError(f"Duplicate client_id detected: {u.client_id}")
        seen_ids.add(u.client_id)

        if u.round_id != ref_round:
            raise ValueError(f"Mixed round_id: expected {ref_round}, got {u.round_id}")
        if u.model_version != ref_version:
            raise ValueError(
                f"Mixed model_version: expected {ref_version}, got {u.model_version}"
            )

        vec = np.asarray(u.vector, dtype=np.float64)
        if vec.ndim != 1 or vec.size == 0:
            raise ValueError(f"Client {u.client_id} update must be a non-empty 1D vector.")
        if not np.all(np.isfinite(vec)):
            raise ValueError(f"Client {u.client_id} update contains NaN or Inf values.")
        vectors.append(vec)

    dim = vectors[0].shape[0]
    for idx, vec in enumerate(vectors):
        if vec.shape[0] != dim:
            raise ValueError(
                f"Inconsistent vector dimension for client {updates[idx].client_id}: "
                f"expected {dim}, got {vec.shape[0]}"
            )

    return np.vstack(vectors)
