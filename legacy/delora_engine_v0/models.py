from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional
import numpy as np


class ClientDecisionStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    NON_IID_PRESERVED = "NON_IID_PRESERVED"
    QUARANTINED_MALICIOUS = "QUARANTINED_MALICIOUS"


@dataclass(frozen=True)
class ClientUpdate:
    client_id: str
    round_id: int
    model_version: str
    vector: np.ndarray
    layer_metadata: Optional[Dict[str, str]] = None


@dataclass(frozen=True)
class ClientScoreRecord:
    client_id: str
    round_id: int
    principal_projection_score: float
    residual_distance: float
    radial_distance: float
    proj_z: float
    residual_z: float
    radial_z: float
    combined_score: float
    threshold: float
    max_pairwise_cosine: float
    self_temporal_cosine: float
    spectral_flag: bool
    temporal_lock_flag: bool
    status: ClientDecisionStatus
    reason: str


@dataclass(frozen=True)
class RoundEvaluationResult:
    round_id: int
    model_version: str
    eigenvalues: List[float]
    eigenvalue_mad_cutoff: float
    energy_ratio: float
    spectral_spike_detected: bool
    scores: List[ClientScoreRecord]
    accepted_client_ids: List[str]
    slashed_client_ids: List[str]
    aggregated_vector: np.ndarray
    aggregation_rule_used: str
    effective_trim_count: int
