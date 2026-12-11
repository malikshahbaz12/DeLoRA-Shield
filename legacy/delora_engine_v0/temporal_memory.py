from typing import Dict, List, Sequence, Tuple
import numpy as np


class TemporalCosineMemory:
    """
    Improvement 4: Tracks cross-epoch directional momentum H_i^{(t)} per client
    and computes pairwise historical cosine similarity S_{i,j} to distinguish
    colluding Sybil rings from honest Non-IID domain specialists.
    """

    def __init__(self, beta: float = 0.3, eps: float = 1e-12):
        if not (0.0 < beta <= 1.0):
            raise ValueError("Momentum parameter beta must be in (0, 1].")
        self.beta = beta
        self.eps = eps
        self._history: Dict[str, np.ndarray] = {}
        self._rounds_seen: Dict[str, int] = {}

    def update_and_score(
        self,
        client_ids: Sequence[str],
        matrix_v: np.ndarray,
        candidate_flags: Sequence[bool],
    ) -> Tuple[np.ndarray, np.ndarray, List[int]]:
        """
        Updates H_i^{(t)} = (1 - beta) H_i^{(t-1)} + beta * (v_i / ||v_i||_2)
        Returns:
          - max_pairwise_cos: max S_{i,j} against other clients (or flagged candidates)
          - self_temporal_cos: cosine similarity between current v_i and previous H_i^{(t-1)}
          - rounds_observed: number of rounds each client has participated in
        """
        n = len(client_ids)
        current_H = []
        self_temporal_cos = np.zeros(n, dtype=np.float64)
        rounds_observed = []

        for idx, cid in enumerate(client_ids):
            vec = matrix_v[idx]
            norm = float(np.linalg.norm(vec))
            unit_vec = vec / (norm + self.eps) if norm > self.eps else np.zeros_like(vec)

            if cid in self._history and self._history[cid].shape == unit_vec.shape:
                prev_h = self._history[cid]
                prev_norm = float(np.linalg.norm(prev_h))
                if prev_norm > self.eps and norm > self.eps:
                    self_temporal_cos[idx] = float(
                        np.dot(unit_vec, prev_h / prev_norm)
                    )
                new_h = (1.0 - self.beta) * prev_h + self.beta * unit_vec
                self._rounds_seen[cid] = self._rounds_seen.get(cid, 1) + 1
            else:
                new_h = unit_vec.copy()
                self._rounds_seen[cid] = 1
                self_temporal_cos[idx] = 0.0

            self._history[cid] = new_h
            current_H.append(new_h)
            rounds_observed.append(self._rounds_seen[cid])

        H_mat = np.vstack(current_H)
        norms = np.linalg.norm(H_mat, axis=1, keepdims=True)
        H_unit = np.divide(H_mat, norms + self.eps)
        sim_matrix = H_unit @ H_unit.T
        np.fill_diagonal(sim_matrix, -1.0)

        # Evaluate max pairwise cosine similarity (prioritizing similarity within flagged candidates)
        max_pairwise_cos = np.zeros(n, dtype=np.float64)
        flagged_indices = [i for i, flag in enumerate(candidate_flags) if flag]

        for i in range(n):
            if len(flagged_indices) >= 2 and candidate_flags[i]:
                peers = [j for j in flagged_indices if j != i]
                max_pairwise_cos[i] = float(np.max(sim_matrix[i, peers]))
            else:
                max_pairwise_cos[i] = float(np.max(sim_matrix[i])) if n > 1 else 0.0

        return max_pairwise_cos, self_temporal_cos, rounds_observed
