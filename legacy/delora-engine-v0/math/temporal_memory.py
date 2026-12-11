"""
DeLoRA-Shield Tier 3: Stateful Temporal Momentum Memory & Collusion Graph Clustering
File: delora-engine/math/temporal_memory.py

Maintains cross-round directional momentum buffers:
    H_i^{(t)} = (1 - beta) * H_i^{(t-1)} + beta * (v_i^{(t)} / ||v_i^{(t)}||_2)  [beta = 0.25]
Computes pairwise inter-client cosine similarity matrix S_ij:
    S_ij = <H_i^{(t)}, H_j^{(t)}> / (||H_i^{(t)}||_2 * ||H_j^{(t)}||_2)

Protects honest Non-IID specialists:
- Honest specialists fluctuate dynamically across optimization batches (E[S_ij] << 0.70).
- Coordinated Sybil swarms maintain rigid collinear lock toward the backdoor trigger (S_ij -> 1.0).
- Enforces dual-condition quarantine: flags a node for slashing only if it exhibits
  both an SVD spectral projection spike AND connected-component collinear clustering (S_ij >= 0.85).
"""

from typing import Dict, List, Set, Tuple, Optional
import numpy as np


class TemporalCosineMemory:
    """
    Tracks cross-round trajectory momentum and pairwise directional collinearity.
    """
    def __init__(self, momentum_beta: float = 0.25, collinear_tau: float = 0.85):
        """
        Args:
            momentum_beta: Momentum coefficient beta in (0, 1] (default 0.25).
            collinear_tau: Pairwise cosine similarity threshold (default 0.85).
        """
        self.beta = momentum_beta
        self.collinear_tau = collinear_tau
        self.historical_memory: Dict[str, np.ndarray] = {}

    def update_history(self, client_id: str, unit_vector: np.ndarray) -> np.ndarray:
        """
        Updates exponential moving average direction vector for client_id:
            H_i^{(t)} = (1 - beta) * H_i^{(t-1)} + beta * v_hat_i^{(t)}
        """
        norm = float(np.linalg.norm(unit_vector))
        v_hat = unit_vector / (norm + 1e-12)

        if client_id in self.historical_memory and self.historical_memory[client_id].shape == v_hat.shape:
            updated = (1.0 - self.beta) * self.historical_memory[client_id] + self.beta * v_hat
            self.historical_memory[client_id] = updated
        else:
            self.historical_memory[client_id] = v_hat.copy()
        return self.historical_memory[client_id]

    def get_history(self, client_id: str) -> Optional[np.ndarray]:
        """Returns the current momentum vector for client_id, if tracked."""
        return self.historical_memory.get(client_id)

    def compute_pairwise_cosine(self, client_ids: List[str]) -> np.ndarray:
        """
        Computes pairwise cosine correlation matrix S across specified client_ids:
            S_ij = <H_i, H_j> / (||H_i|| * ||H_j||)
        """
        k = len(client_ids)
        S = np.eye(k, dtype=np.float32)

        norms = {}
        for cid in client_ids:
            h = self.historical_memory.get(cid)
            if h is not None:
                norms[cid] = float(np.linalg.norm(h)) + 1e-12
            else:
                norms[cid] = 1.0

        for i in range(k):
            cid_a = client_ids[i]
            h_a = self.historical_memory.get(cid_a)
            if h_a is None:
                continue
            norm_a = norms[cid_a]

            for j in range(i + 1, k):
                cid_b = client_ids[j]
                h_b = self.historical_memory.get(cid_b)
                if h_b is None:
                    continue
                norm_b = norms[cid_b]

                cos_sim = float(np.dot(h_a, h_b) / (norm_a * norm_b))
                S[i, j] = cos_sim
                S[j, i] = cos_sim
        return S

    def get_max_collinearity(self, client_id: str, other_ids: List[str]) -> float:
        """
        Returns maximum pairwise cosine correlation between client_id and any other ID.
        """
        h_a = self.historical_memory.get(client_id)
        if h_a is None:
            return 0.0
        norm_a = float(np.linalg.norm(h_a)) + 1e-12

        max_cos = 0.0
        for oid in other_ids:
            if oid == client_id:
                continue
            h_b = self.historical_memory.get(oid)
            if h_b is None:
                continue
            norm_b = float(np.linalg.norm(h_b)) + 1e-12
            cos_sim = float(np.dot(h_a, h_b) / (norm_a * norm_b))
            if cos_sim > max_cos:
                max_cos = cos_sim
        return max_cos

    def cluster_collusive_candidates(self, candidate_ids: List[str]) -> List[str]:
        """
        Graph Bipartitioning Logic:
        Constructs undirected graph G = (V, E) where vertices are candidate_ids.
        Edge exists if S_ij >= collinear_tau.
        Nodes residing in connected components of size >= 2 are confirmed colluding Sybils.
        Isolated nodes (such as single Non-IID specialists) are preserved without slashing.
        """
        if len(candidate_ids) < 2:
            return []

        adj: Dict[str, Set[str]] = {cid: set() for cid in candidate_ids}
        norms = {
            cid: float(np.linalg.norm(self.historical_memory[cid])) + 1e-12
            for cid in candidate_ids
            if cid in self.historical_memory
        }

        for i, cid_a in enumerate(candidate_ids):
            if cid_a not in self.historical_memory:
                continue
            h_a = self.historical_memory[cid_a]
            norm_a = norms[cid_a]

            for j in range(i + 1, len(candidate_ids)):
                cid_b = candidate_ids[j]
                if cid_b not in self.historical_memory:
                    continue
                h_b = self.historical_memory[cid_b]
                norm_b = norms[cid_b]

                cos_sim = float(np.dot(h_a, h_b) / (norm_a * norm_b))
                if cos_sim >= self.collinear_tau:
                    adj[cid_a].add(cid_b)
                    adj[cid_b].add(cid_a)

        # Connected component traversal via BFS
        visited: Set[str] = set()
        confirmed_malicious: List[str] = []

        for cid in candidate_ids:
            if cid not in visited:
                component: List[str] = []
                queue = [cid]
                visited.add(cid)

                while queue:
                    curr = queue.pop(0)
                    component.append(curr)
                    for neighbor in adj[curr]:
                        if neighbor not in visited:
                            visited.add(neighbor)
                            queue.append(neighbor)

                if len(component) >= 2:
                    confirmed_malicious.extend(component)

        return sorted(list(set(confirmed_malicious)))


# Alias for backward compatibility
TemporalMemoryTracker = TemporalCosineMemory
