"""
DeLoRA-Shield Tier 3: Core Numerical Models & Strict Input Validation
File: delora-engine/models.py

Defines:
- ClientUpdate: Ingested canonical parameter update representation
- validate_client_updates: Strict zero-trust input validation rejecting:
    * < 2 updates
    * duplicate client IDs
    * mixed/mismatched round IDs or model versions
    * inconsistent vector dimensions
    * empty vectors
    * NaN or Infinite values
- AnomalyScore: Detailed analytical audit scores (residual, radial, projection, temporal)
- RoundResult: Complete consensus output with aggregated vectors
"""

import math
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
import numpy as np


@dataclass(frozen=True)
class ClientUpdate:
    """
    Represents an ingested LoRA parameter update from a participating edge node.
    """
    client_id: str
    round_id: int
    model_version: str
    vector: np.ndarray  # 1D Float32 Little-Endian array
    ipfs_cid: str = ""
    commitment_hash: str = ""


@dataclass
class AnomalyScore:
    """
    Detailed anomaly inspection metrics for a client update.
    Combines orthogonal residual distance, radial distance, principal eigenvector projection,
    and cross-round temporal collinearity.
    """
    client_id: str
    projection_score: float      # |<v_i, u_1>|^2 along principal eigenvector
    residual_distance: float     # Orthogonal distance to subspace
    radial_distance: float       # Deviation from median vector norm
    combined_score: float        # Unified residual + radial score
    temporal_collinearity: float # Max pairwise cosine similarity in historical buffer
    is_anomalous: bool           # True if flagged as malicious
    audit_reason: str            # Human-readable justification matching mathematical formula


@dataclass
class RoundResult:
    """
    Final output of an off-chain arbitration round.
    """
    round_id: int
    accepted_client_ids: List[str]
    slashed_client_ids: List[str]
    global_model_vector: np.ndarray
    dominant_eigenvalue: float
    threshold_value: float
    execution_time_ms: float = 0.0


def validate_client_updates(updates: List[ClientUpdate]) -> None:
    """
    Enforces strict zero-trust validation on batch of client updates.
    Raises ValueError with explicit descriptive error on any violation:
    - Fewer than 2 updates
    - Duplicate client IDs
    - Inconsistent round IDs across the batch
    - Inconsistent model versions across the batch
    - Inconsistent vector dimensions
    - Empty vectors
    - NaN or Infinite values in any update
    """
    if updates is None or len(updates) < 2:
        raise ValueError(
            f"Zero-trust validation failed: At least 2 client updates required for Byzantine inspection (received {len(updates) if updates is not None else 0})"
        )

    client_ids = set()
    first_round = updates[0].round_id
    first_model = updates[0].model_version
    expected_dim = None

    for i, u in enumerate(updates):
        # 1. Duplicate client ID check
        cid_lower = u.client_id.lower()
        if cid_lower in client_ids:
            raise ValueError(
                f"Zero-trust validation failed: Duplicate client ID detected: '{u.client_id}'"
            )
        client_ids.add(cid_lower)

        # 2. Inconsistent round ID check
        if u.round_id != first_round:
            raise ValueError(
                f"Zero-trust validation failed: Mixed round IDs in batch. Client '{u.client_id}' has round {u.round_id}, expected {first_round}"
            )

        # 3. Inconsistent model version check
        if u.model_version != first_model:
            raise ValueError(
                f"Zero-trust validation failed: Mixed model versions in batch. Client '{u.client_id}' has model '{u.model_version}', expected '{first_model}'"
            )

        # 4. Vector checks
        vec = u.vector
        if not isinstance(vec, np.ndarray):
            raise ValueError(
                f"Zero-trust validation failed: Client '{u.client_id}' update vector must be a numpy.ndarray, got {type(vec)}"
            )

        if vec.size == 0 or len(vec.shape) == 0:
            raise ValueError(
                f"Zero-trust validation failed: Client '{u.client_id}' submitted an empty update vector"
            )

        if expected_dim is None:
            expected_dim = vec.size
        elif vec.size != expected_dim:
            raise ValueError(
                f"Zero-trust validation failed: Inconsistent vector dimensions. Client '{u.client_id}' has dimension {vec.size}, expected {expected_dim}"
            )

        # 5. NaN and Inf Rejection
        if np.isnan(vec).any():
            raise ValueError(
                f"Zero-trust validation failed: Client '{u.client_id}' vector contains NaN (Not-a-Number) values"
            )
        if np.isinf(vec).any():
            raise ValueError(
                f"Zero-trust validation failed: Client '{u.client_id}' vector contains Infinite values"
            )
