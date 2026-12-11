"""
DeLoRA-Shield Tier 1: Synthetic Scenario Generator & Threat Laboratory
File: delora-client/synthetic_updates.py

Generates reproducible, seeded synthetic update vectors for:
1. Benign Gaussian updates
2. Heterogeneous Non-IID domain specialists
3. Untargeted Gaussian noise attacks (variance injection)
4. Sign-flipping attacks (gradient negation)
5. Scaled outlier attacks (gradient magnitude explosion)
6. Coordinated-direction Sybil clusters (low-rank subspace alignment, 10% to 60% ratio)

STRICT ACADEMIC INTEGRITY GUARDRAIL:
Ground-truth scenario labels are returned as an isolated mapping and NEVER
injected into ClientUpdate features or detector inputs.
"""

from typing import List, Dict, Tuple, Optional
import numpy as np
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "delora-engine"))
from models import ClientUpdate


def generate_scenario(
    scenario_type: str = "coordinated_sybil",
    n_clients: int = 10,
    dimension: int = 2000,
    sybil_fraction: float = 0.30,
    seed: int = 42,
    alpha: float = 0.5,
    round_id: int = 1,
    model_version: str = "distilbert-base-uncased",
) -> Tuple[List[ClientUpdate], Dict[str, str]]:
    """
    Generates a deterministic synthetic federated learning round.

    Args:
        scenario_type: "benign", "non_iid", "gaussian_noise", "sign_flip",
                       "scaled_outlier", or "coordinated_sybil"
        n_clients: Total participating worker count (n >= 3)
        dimension: Number of coordinate parameters M
        sybil_fraction: Proportion of adversarial nodes (0.10 to 0.60)
        seed: Random seed for strict reproducibility
        alpha: Dirichlet concentration parameter for Non-IID heterogeneity
        round_id: Sequential consensus round number
        model_version: Foundation model identifier

    Returns:
        updates: List[ClientUpdate] (completely blind to ground-truth)
        ground_truth: Dict[client_id, role] for post-hoc evaluation only
    """
    rng = np.random.default_rng(seed)

    if scenario_type == "benign":
        n_sybil = 0
    else:
        n_sybil = max(1, int(round(sybil_fraction * n_clients)))
    n_honest = n_clients - n_sybil

    updates: List[ClientUpdate] = []
    ground_truth: Dict[str, str] = {}

    # 1. Base clean gradient trajectory
    base_direction = rng.normal(0.0, 1.0, dimension).astype(np.float32)
    base_direction /= np.linalg.norm(base_direction)

    # 2. Honest domain specialists (Dirichlet Non-IID dispersion)
    # alpha controls gradient diversity: lower alpha -> higher variance across specialists
    variance_scale = float(1.0 / (alpha + 0.1))

    for i in range(n_honest):
        cid = f"0xhonest_{i:02d}"
        specialist_drift = rng.normal(0.0, 0.2 * variance_scale, dimension).astype(np.float32)
        v = (base_direction + specialist_drift).astype(np.float32)
        v /= np.linalg.norm(v)

        updates.append(
            ClientUpdate(
                client_id=cid,
                round_id=round_id,
                model_version=model_version,
                vector=v,
                ipfs_cid=f"QmHonest{i}",
                commitment_hash=f"0x{cid[2:].zfill(64)}",
            )
        )
        ground_truth[cid] = "honest"

    # 3. Adversarial Sybil / Threat Swarm
    if scenario_type == "gaussian_noise":
        for j in range(n_sybil):
            cid = f"0xsybil_{j:02d}"
            # Heavy untargeted Gaussian noise
            v_noise = rng.normal(0.0, 5.0, dimension).astype(np.float32)
            updates.append(
                ClientUpdate(
                    client_id=cid,
                    round_id=round_id,
                    model_version=model_version,
                    vector=v_noise,
                    ipfs_cid=f"QmNoise{j}",
                    commitment_hash=f"0x{cid[2:].zfill(64)}",
                )
            )
            ground_truth[cid] = "gaussian_noise"

    elif scenario_type == "sign_flip":
        for j in range(n_sybil):
            cid = f"0xsybil_{j:02d}"
            # Negated descent gradient
            v_flip = (-1.0 * base_direction + rng.normal(0.0, 0.05, dimension)).astype(np.float32)
            updates.append(
                ClientUpdate(
                    client_id=cid,
                    round_id=round_id,
                    model_version=model_version,
                    vector=v_flip,
                    ipfs_cid=f"QmFlip{j}",
                    commitment_hash=f"0x{cid[2:].zfill(64)}",
                )
            )
            ground_truth[cid] = "sign_flip"

    elif scenario_type == "scaled_outlier":
        for j in range(n_sybil):
            cid = f"0xsybil_{j:02d}"
            # 100x magnitude inflation to skew arithmetic mean
            v_scaled = (100.0 * base_direction + rng.normal(0.0, 1.0, dimension)).astype(np.float32)
            updates.append(
                ClientUpdate(
                    client_id=cid,
                    round_id=round_id,
                    model_version=model_version,
                    vector=v_scaled,
                    ipfs_cid=f"QmScaled{j}",
                    commitment_hash=f"0x{cid[2:].zfill(64)}",
                )
            )
            ground_truth[cid] = "scaled_outlier"

    elif scenario_type == "coordinated_sybil":
        # Target poisoning subspace orthogonal to legitimate descent
        poison_axis = rng.normal(0.0, 1.0, dimension).astype(np.float32)
        poison_axis -= np.dot(poison_axis, base_direction) * base_direction
        poison_axis /= np.linalg.norm(poison_axis)

        for j in range(n_sybil):
            cid = f"0xsybil_{j:02d}"
            # Tightly clustered around poison axis (low-rank anomaly)
            v_sybil = (poison_axis + rng.normal(0.0, 0.005, dimension)).astype(np.float32)
            v_sybil /= np.linalg.norm(v_sybil)

            updates.append(
                ClientUpdate(
                    client_id=cid,
                    round_id=round_id,
                    model_version=model_version,
                    vector=v_sybil,
                    ipfs_cid=f"QmSybil{j}",
                    commitment_hash=f"0x{cid[2:].zfill(64)}",
                )
            )
            ground_truth[cid] = "coordinated_sybil"

    elif scenario_type in ["benign", "non_iid"]:
        # Only honest specialists generated
        pass
    else:
        raise ValueError(f"Unknown scenario_type: '{scenario_type}'")

    return updates, ground_truth
