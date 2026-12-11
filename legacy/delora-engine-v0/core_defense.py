#!/usr/bin/env python3
"""
DeLoRA-Shield Defense Firewall Engine
File: delora-engine/core_defense.py

Combines:
1. Float32 Canonicalization and Unit Normalization
2. Median-Centered Sample Covariance and SVD
3. Dynamic Outlier Threshold via Spectrum MAD + Energy Ratio
4. Principal Eigenvector Projection Scoring
5. Stateful Temporal Memory with Momentum Decay (beta=0.25)
6. Pairwise Cosine Collinear Graph Clustering (tau=0.85)
7. Coordinate-Wise Trimmed Mean Aggregation (alpha_trim=0.10)
"""

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple
import numpy as np
from scipy import linalg


@dataclass(frozen=True)
class NormalizedClientPayload:
    client_address: str
    round_id: int
    vector: np.ndarray  # Canonical float32 1D adapter coordinates


@dataclass
class DefenseDecision:
    accepted_clients: List[str]
    malicious_clients: List[str]
    dominant_eigenvalue: float
    dynamic_threshold: float
    energy_ratio: float
    is_spectral_spike: bool
    aggregated_vector: np.ndarray
    client_scores: Dict[str, float]


class DeLoRAShieldFirewall:
    def __init__(
        self,
        momentum_beta: float = 0.25,
        collinear_tau: float = 0.85,
        gamma: float = 3.5,
        energy_tau: float = 0.35,
        trim_fraction: float = 0.10,
    ):
        self.beta = momentum_beta
        self.collinear_tau = collinear_tau
        self.gamma = gamma
        self.energy_tau = energy_tau
        self.trim_fraction = trim_fraction
        self.historical_memory: Dict[str, np.ndarray] = {}

    def inspect_and_aggregate(
        self,
        payloads: List[NormalizedClientPayload]
    ) -> DefenseDecision:
        n = len(payloads)
        if n < 3:
            raise ValueError(
                f"Insufficient participating nodes for Byzantine inspection (minimum 3 required, got {n})"
            )

        M = payloads[0].vector.shape[0]
        matrix_V = np.empty((n, M), dtype=np.float32)

        for i, payload in enumerate(payloads):
            norm = float(np.linalg.norm(payload.vector))
            matrix_V[i] = payload.vector / (norm + 1e-12)

        # 1. Centering (Robust empirical covariance centering)
        center_vec = np.mean(matrix_V, axis=0)
        centered_V = matrix_V - center_vec

        # 2. Covariance & SVD Extraction in sample space R^(n x n)
        cov_matrix = (1.0 / n) * np.dot(centered_V, centered_V.T)
        U, S, _ = linalg.svd(cov_matrix, full_matrices=False)

        dominant_eigenvalue = float(S[0])
        u1 = U[:, 0]

        # 3. Dynamic Thresholding Formulation via Median Absolute Deviation (MAD)
        median_eig = float(np.median(S))
        mad_eig = float(np.median(np.abs(S - median_eig)))
        dynamic_threshold = float(median_eig + self.gamma * max(mad_eig, 1e-6))

        total_energy = float(np.sum(S)) + 1e-12
        energy_ratio = float(dominant_eigenvalue / total_energy)
        uniform_energy = 1.5 / n
        is_spectral_spike = bool(
            (dominant_eigenvalue > dynamic_threshold and energy_ratio >= uniform_energy)
            or (energy_ratio >= self.energy_tau)
        )

        # 4. Projection Scoring: Coordinate projection onto leading eigenvector u1
        # Projection score along dominant axis: Score(i) = |U[i, 0]|^2
        client_scores_arr = np.square(np.abs(U[:, 0]))

        cand_median = float(np.median(client_scores_arr))
        cand_mad = float(np.median(np.abs(client_scores_arr - cand_median)))
        # Upper quartile / dynamic baseline per specification:
        score_cutoff = min(
            float(np.percentile(client_scores_arr, 60)),
            float(cand_median + 0.8 * max(cand_mad, 1e-6))
        )
        uniform_baseline = 1.05 / n

        candidate_malicious_indices = [
            i for i in range(n)
            if (client_scores_arr[i] >= score_cutoff or client_scores_arr[i] >= uniform_baseline) and is_spectral_spike
        ]

        # 5. Temporal Cosine Memory Verification
        for i, payload in enumerate(payloads):
            addr = payload.client_address
            unit_v = matrix_V[i]
            if addr in self.historical_memory:
                self.historical_memory[addr] = (
                    (1.0 - self.beta) * self.historical_memory[addr] + self.beta * unit_v
                )
            else:
                self.historical_memory[addr] = unit_v.copy()

        # Check Collinear Alignment via Graph Clustering among candidate malicious cluster
        confirmed_malicious: List[str] = []
        if len(candidate_malicious_indices) >= 2:
            adj: Dict[int, Set[int]] = {idx: set() for idx in candidate_malicious_indices}
            for idx_a in candidate_malicious_indices:
                addr_a = payloads[idx_a].client_address
                h_a = self.historical_memory[addr_a]
                norm_a = float(np.linalg.norm(h_a)) + 1e-12

                for idx_b in candidate_malicious_indices:
                    if idx_a == idx_b:
                        continue
                    addr_b = payloads[idx_b].client_address
                    h_b = self.historical_memory[addr_b]
                    norm_b = float(np.linalg.norm(h_b)) + 1e-12

                    cos_sim = float(np.dot(h_a, h_b) / (norm_a * norm_b))
                    if cos_sim >= self.collinear_tau:
                        adj[idx_a].add(idx_b)
                        adj[idx_b].add(idx_a)

            # Connected components of size >= 2
            visited: Set[int] = set()
            for idx in candidate_malicious_indices:
                if idx not in visited:
                    component: List[int] = []
                    q = [idx]
                    visited.add(idx)
                    while q:
                        cur = q.pop(0)
                        component.append(cur)
                        for nb in adj[cur]:
                            if nb not in visited:
                                visited.add(nb)
                                q.append(nb)
                    if len(component) >= 2:
                        for c_idx in component:
                            confirmed_malicious.append(payloads[c_idx].client_address)

        confirmed_malicious = sorted(list(set(confirmed_malicious)))
        accepted_payloads = [p for p in payloads if p.client_address not in confirmed_malicious]
        accepted_addresses = [p.client_address for p in accepted_payloads]

        # 6. Coordinate-Wise Trimmed Mean Aggregation
        clean_matrix = np.array([p.vector for p in accepted_payloads], dtype=np.float32)
        aggregated_update = self._coordinate_trimmed_mean(clean_matrix, trim_fraction=self.trim_fraction)

        scores_dict = {payloads[i].client_address: float(client_scores_arr[i]) for i in range(n)}

        return DefenseDecision(
            accepted_clients=accepted_addresses,
            malicious_clients=confirmed_malicious,
            dominant_eigenvalue=dominant_eigenvalue,
            dynamic_threshold=dynamic_threshold,
            energy_ratio=energy_ratio,
            is_spectral_spike=is_spectral_spike,
            aggregated_vector=aggregated_update,
            client_scores=scores_dict,
        )

    @staticmethod
    def _coordinate_trimmed_mean(matrix: np.ndarray, trim_fraction: float) -> np.ndarray:
        num_clients, coords = matrix.shape
        k = int(np.floor(trim_fraction * num_clients))

        if num_clients - 2 * k < 1 or k == 0 or num_clients <= 3:
            return np.mean(matrix, axis=0)

        sorted_matrix = np.sort(matrix, axis=0)
        trimmed = sorted_matrix[k : num_clients - k, :]
        return np.mean(trimmed, axis=0)
