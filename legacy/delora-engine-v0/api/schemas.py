"""
DeLoRA-Shield Tier 3: API Request/Response Schemas
File: delora-engine/api/schemas.py

Pydantic v2 schemas for:
- Round execution requests and responses
- 3D PCA coordinate models
- Client audit inspection
- Benchmark triggers and outputs
- On-chain status and transaction event streams
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class RunRoundRequest(BaseModel):
    mode: str = Field(default="synthetic", description="'synthetic' or 'cached_qlora'")
    scenario_type: str = Field(default="coordinated_sybil", description="Threat or benign scenario type")
    n_clients: int = Field(default=10, ge=3, le=50, description="Total node count")
    sybil_fraction: float = Field(default=0.30, ge=0.0, le=0.60, description="Adversarial contamination ratio")
    alpha: float = Field(default=0.5, description="Dirichlet Non-IID concentration parameter")
    trim_fraction: float = Field(default=0.10, ge=0.0, le=0.40, description="Trimmed mean fraction per tail")
    dimension: int = Field(default=2000, description="Parameter coordinate vector length M")
    seed: int = Field(default=42, description="Random seed for strict reproducibility")
    trigger_on_chain_settlement: bool = Field(default=True, description="Execute on-chain slashing if chain online")


class Node3DCoordinate(BaseModel):
    client_id: str
    x: float
    y: float
    z: float
    projection_score: float
    residual_distance: float
    radial_distance: float
    temporal_collinearity: float
    is_malicious: bool
    status_label: str  # 'ACCEPTED', 'NON-IID PRESERVED', 'SLASHED'


class RoundDetailResponse(BaseModel):
    round_id: int
    timestamp: int
    mode: str
    scenario_type: str
    total_clients: int
    accepted_count: int
    slashed_count: int
    dominant_eigenvalue: float
    dynamic_threshold: float
    energy_ratio: float
    is_spectral_spike: bool
    singular_values: List[float]
    nodes_3d: List[Node3DCoordinate]
    accepted_client_ids: List[str]
    slashed_client_ids: List[str]
    audit_reasons: Dict[str, str]
    on_chain_tx: Optional[Dict[str, Any]] = None
    execution_time_ms: float


class ClientHistoryResponse(BaseModel):
    client_id: str
    rounds_participated: List[int]
    status_history: List[str]
    latest_momentum_norm: float
    pairwise_collinearities: Dict[str, float]
    slashed: bool


class ChainStatusResponse(BaseModel):
    connected: bool
    chain_id: int
    network_name: str
    block_number: int
    reporter_address: Optional[str]
    contracts: Dict[str, str]
    execution_mode: str  # 'LIVE_CHAIN' or 'SYNTHETIC_OFFLINE'


class ChainEvent(BaseModel):
    tx_hash: str
    block_number: int
    event_type: str  # 'StakeDeposited', 'CommitmentSubmitted', 'UpdateRevealed', 'StakeSlashed'
    status: str      # 'pending', 'confirmed', 'failed'
    details: Dict[str, Any]
    gas_used: int
    timestamp: int
