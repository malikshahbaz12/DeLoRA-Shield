from typing import Optional, Sequence
import numpy as np
from scipy import linalg
from .aggregation import robust_aggregate
from .canonicalizer import validate_client_updates
from .models import ClientDecisionStatus, ClientScoreRecord, ClientUpdate, RoundEvaluationResult
from .temporal_memory import TemporalCosineMemory


def _robust_mad_zscore(values: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    """Computes scale-invariant one-sided positive MAD Z-scores."""
    med = float(np.median(values))
    mad = float(np.median(np.abs(values - med)))
    scale = 1.4826 * mad
    if scale < eps:
        scale = float(np.std(values))
    if scale < eps:
        return np.zeros_like(values, dtype=np.float64)
    return np.maximum(0.0, (values - med) / (scale + eps))


def evaluate_round(
    updates: Sequence[ClientUpdate],
    threshold: float = 2.5,
    cosine_lock_threshold: float = 0.85,
    trim_count: int = 1,
    aggregation_mode: str = "trimmed_mean",
    temporal_memory: Optional[TemporalCosineMemory] = None,
    require_multi_round_for_slash: bool = True,
    eps: float = 1e-10,
) -> RoundEvaluationResult:
    """
    Executes Improvements 2, 3, 4, and 5:
    - Validates updates & guards against degenerate zero-variance matrices.
    - Computes covariance SVD & dynamic MAD cutoff (tau = median(Lambda) + 3 * MAD(Lambda)).
    - Computes principal projection, orthogonal residual, and radial sub-scores with aligned reasons.
    - Applies Temporal Cosine Memory dual-condition quarantine to protect honest Non-IID clients.
    - Aggregates verified updates using small-sample guarded coordinate-wise trimmed mean.
    """
    if threshold <= 0:
        raise ValueError("Anomaly threshold must be positive.")

    matrix_v = validate_client_updates(updates)
    n_clients, _ = matrix_v.shape
    client_ids = [u.client_id for u in updates]
    round_id = updates[0].round_id
    model_version = updates[0].model_version

    # Robust coordinate-wise median centering
    center = np.median(matrix_v, axis=0)
    centered = matrix_v - center
    radial_norms = np.linalg.norm(centered, axis=1)

    # Improvement 5: Degenerate zero-variance matrix guard
    if float(np.max(radial_norms)) < eps:
        records = [
            ClientScoreRecord(
                client_id=cid,
                round_id=round_id,
                principal_projection_score=0.0,
                residual_distance=0.0,
                radial_distance=0.0,
                proj_z=0.0,
                residual_z=0.0,
                radial_z=0.0,
                combined_score=0.0,
                threshold=threshold,
                max_pairwise_cosine=1.0,
                self_temporal_cosine=1.0,
                spectral_flag=False,
                temporal_lock_flag=False,
                status=ClientDecisionStatus.ACCEPTED,
                reason="ACCEPTED: degenerate zero-variance batch (all client updates identical).",
            )
            for cid in client_ids
        ]
        agg_vec, rule_used, eff_trim = robust_aggregate(matrix_v, aggregation_mode, trim_count)
        return RoundEvaluationResult(
            round_id=round_id,
            model_version=model_version,
            eigenvalues=[0.0] * n_clients,
            eigenvalue_mad_cutoff=0.0,
            energy_ratio=0.0,
            spectral_spike_detected=False,
            scores=records,
            accepted_client_ids=client_ids,
            slashed_client_ids=[],
            aggregated_vector=agg_vec,
            aggregation_rule_used=rule_used,
            effective_trim_count=eff_trim,
        )

    # Improvement 3: Sample covariance SVD & Dynamic MAD Cutoff
    # Using SVD of centered / sqrt(n): singular values squared equal eigenvalues of (1/n) V_c V_c^T
    _, singular_vals, vt = linalg.svd(centered / np.sqrt(n_clients), full_matrices=False)
    eigenvalues = (singular_vals ** 2).astype(np.float64)

    eig_med = float(np.median(eigenvalues))
    eig_mad = float(np.median(np.abs(eigenvalues - eig_med)))
    eig_mad_cutoff = eig_med + 3.0 * max(eig_mad, eps)
    tail_sum = float(np.sum(eigenvalues[1:])) + eps
    energy_ratio = float(eigenvalues[0] / tail_sum) if eigenvalues.size > 1 else 1.0
    spectral_spike_detected = bool(eigenvalues[0] > eig_mad_cutoff and energy_ratio > 0.35)

    # Improvement 2: Explicit Sub-Score Calculation (Projection, Residual, Radial)
    u1 = vt[0]  # Leading right-singular vector in R^M
    projections = centered @ u1
    principal_proj_scores = projections ** 2
    reconstructed = np.outer(projections, u1)
    residual_vectors = centered - reconstructed
    residual_distances = np.linalg.norm(residual_vectors, axis=1)
    median_radius = float(np.median(radial_norms))
    radial_distances = np.abs(radial_norms - median_radius)

    proj_z = _robust_mad_zscore(principal_proj_scores, eps)
    res_z = _robust_mad_zscore(residual_distances, eps)
    rad_z = _robust_mad_zscore(radial_distances, eps)

    # Combine sub-scores: weight principal projection when spectral spike is present
    if spectral_spike_detected:
        combined_scores = 0.50 * proj_z + 0.25 * res_z + 0.25 * rad_z
    else:
        combined_scores = 0.20 * proj_z + 0.40 * res_z + 0.40 * rad_z

    spectral_flags = [bool(score > threshold) for score in combined_scores]

    # Improvement 4: Temporal Cosine Memory & Dual-Condition Quarantine
    if temporal_memory is not None:
        max_pair_cos, self_temp_cos, rounds_obs = temporal_memory.update_and_score(
            client_ids, matrix_v, spectral_flags
        )
    else:
        # Stateless fallback if no memory instance is supplied
        temp_mem = TemporalCosineMemory()
        max_pair_cos, self_temp_cos, rounds_obs = temp_mem.update_and_score(
            client_ids, matrix_v, spectral_flags
        )

    records = []
    accepted_ids = []
    slashed_ids = []

    for i, cid in enumerate(client_ids):
        spec_flag = spectral_flags[i]
        pair_lock = max_pair_cos[i] >= cosine_lock_threshold
        self_lock = rounds_obs[i] >= 2 and self_temp_cos[i] >= cosine_lock_threshold
        temp_flag = bool(pair_lock or self_lock or not require_multi_round_for_slash)

        if spec_flag and temp_flag:
            status = ClientDecisionStatus.QUARANTINED_MALICIOUS
            slashed_ids.append(cid)
            reason = (
                f"QUARANTINED: combined_score={combined_scores[i]:.2f} > threshold={threshold:.2f} "
                f"[proj_z={proj_z[i]:.2f}, residual_z={res_z[i]:.2f}, radial_z={rad_z[i]:.2f}] "
                f"and temporal_lock=True (max_pair_cos={max_pair_cos[i]:.2f}, "
                f"self_cos={self_temp_cos[i]:.2f} >= {cosine_lock_threshold:.2f})."
            )
        elif spec_flag and not temp_flag:
            status = ClientDecisionStatus.NON_IID_PRESERVED
            accepted_ids.append(cid)
            reason = (
                f"NON_IID_PRESERVED: single-round spectral spike (combined_score={combined_scores[i]:.2f} "
                f"> threshold={threshold:.2f} [proj_z={proj_z[i]:.2f}, residual_z={res_z[i]:.2f}, "
                f"radial_z={rad_z[i]:.2f}]), but temporal_lock=False "
                f"(max_pair_cos={max_pair_cos[i]:.2f}, self_cos={self_temp_cos[i]:.2f} < {cosine_lock_threshold:.2f})."
            )
        else:
            status = ClientDecisionStatus.ACCEPTED
            accepted_ids.append(cid)
            reason = (
                f"ACCEPTED: combined_score={combined_scores[i]:.2f} <= threshold={threshold:.2f} "
                f"[proj_z={proj_z[i]:.2f}, residual_z={res_z[i]:.2f}, radial_z={rad_z[i]:.2f}]."
            )

        records.append(
            ClientScoreRecord(
                client_id=cid,
                round_id=round_id,
                principal_projection_score=float(principal_proj_scores[i]),
                residual_distance=float(residual_distances[i]),
                radial_distance=float(radial_distances[i]),
                proj_z=float(proj_z[i]),
                residual_z=float(res_z[i]),
                radial_z=float(rad_z[i]),
                combined_score=float(combined_scores[i]),
                threshold=float(threshold),
                max_pairwise_cosine=float(max_pair_cos[i]),
                self_temporal_cosine=float(self_temp_cos[i]),
                spectral_flag=spec_flag,
                temporal_lock_flag=temp_flag,
                status=status,
                reason=reason,
            )
        )

    # Ensure at least 1 client is aggregated even if all were flagged in an extreme edge case
    accepted_indices = [i for i, cid in enumerate(client_ids) if cid in accepted_ids]
    if not accepted_indices:
        best_idx = int(np.argmin(combined_scores))
        accepted_indices = [best_idx]
        accepted_ids = [client_ids[best_idx]]

    agg_vec, rule_used, eff_trim = robust_aggregate(
        matrix_v[accepted_indices], mode=aggregation_mode, trim_count=trim_count
    )

    return RoundEvaluationResult(
        round_id=round_id,
        model_version=model_version,
        eigenvalues=[float(v) for v in eigenvalues],
        eigenvalue_mad_cutoff=eig_mad_cutoff,
        energy_ratio=energy_ratio,
        spectral_spike_detected=spectral_spike_detected,
        scores=records,
        accepted_client_ids=accepted_ids,
        slashed_client_ids=slashed_ids,
        aggregated_vector=agg_vec,
        aggregation_rule_used=rule_used,
        effective_trim_count=eff_trim,
    )
