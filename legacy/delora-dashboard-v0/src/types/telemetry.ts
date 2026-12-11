export interface NodeTelemetry {
  address: string;
  id?: string;
  role: 'honest' | 'sybil';
  domain?: string;
  status: 'Active' | 'Slashed' | 'Pending' | 'Flagged';
  position: [number, number, number];
  projection_score: number;
  projectionScore?: number;
  temporal_persistence: number;
  cosineSim?: number;
  residualDistance?: number;
  radialDistance?: number;
  auditReason?: string;
  staked_amount: number;
  commitment_hash?: string;
}

export interface SlashingLog {
  block_number: number;
  tx_hash: string;
  bad_node: string;
  commitment_hash?: string;
  classification: string;
  slashed_amount: number;
  burned: number;
  rewarded: number;
  timestamp: string;
}

export interface DeAIModelProfile {
  id: string;
  name: string;
  category: string;
  parameters: string;
  lora_rank: number;
  hidden_dim: number;
  target_layers: string[];
  dti_coordinates: number;
  format: string;
  vram_req?: string;
  throughput?: string;
}

export interface AuditCertificate {
  certificate_id: string;
  protocol: string;
  timestamp: string;
  round_id: number;
  active_model: string;
  spectral_defense_verdict: {
    dominant_eigenvalue_lambda_1: number;
    marchenko_pastur_upper_bound: number;
    mad_cutoff_threshold: number;
    spectral_energy_ratio: number;
    anomaly_detected: boolean;
    sybil_subspace_quarantined: boolean;
  };
  node_census: {
    total_participants: number;
    verified_honest_nodes: number;
    confiscated_sybil_nodes: number;
    false_positive_identification_rate: string;
  };
  onchain_slashing_proof: {
    slashing_contract: string;
    chain_id: number;
    standard: string;
    settlement_burn_ratio: string;
  };
  aggregated_model_merkle_root: string;
  regulatory_compliance: string;
}

export interface TelemetryData {
  current_round_id: number;
  current_phase: string;
  global_loss: number;
  spectral_energy_ratio: number;
  svd_threshold: number;
  temporal_threshold: number;
  is_anomaly_detected: boolean;
  lambda_1?: number;
  mad_threshold?: number;
  marchenko_pastur_cutoff?: number;
  singular_values?: number[];
  nodes: NodeTelemetry[];
  slashing_logs: SlashingLog[];
  active_model?: string;
}

export interface Node3DCoordinate {
  client_id: string;
  x: number;
  y: number;
  z: number;
  projection_score: number;
  residual_distance: number;
  radial_distance: number;
  temporal_collinearity: number;
  is_malicious: boolean;
  status_label: 'ACCEPTED' | 'NON-IID PRESERVED' | 'SLASHED';
}

export interface RoundDetail {
  round_id: number;
  timestamp: number;
  mode: string;
  scenario_type: string;
  total_clients: number;
  accepted_count: number;
  slashed_count: number;
  dominant_eigenvalue: number;
  dynamic_threshold: number;
  energy_ratio: number;
  is_spectral_spike: boolean;
  singular_values: number[];
  nodes_3d: Node3DCoordinate[];
  accepted_client_ids: string[];
  slashed_client_ids: string[];
  audit_reasons: Record<string, string>;
  on_chain_tx?: {
    tx_hash?: string;
    block_number?: number;
    burned_tokens?: number;
    status?: string;
    error?: string;
  } | null;
  execution_time_ms: number;
}

export interface BenchmarkRecord {
  scenario: string;
  sybil_fraction: string | number;
  alpha: string | number;
  defense: string;
  precision: string | number;
  recall: string | number;
  f1: string | number;
  fpir: string | number;
  l2_error: string | number;
  runtime_ms: string | number;
  round_id?: string | number;
}

export interface ChainStatus {
  connected: boolean;
  chain_id: number;
  network_name: string;
  block_number: number;
  reporter_address?: string | null;
  contracts: Record<string, string>;
  execution_mode: 'LIVE_CHAIN' | 'SYNTHETIC_OFFLINE';
}

export interface ChainEventItem {
  tx_hash: string;
  block_number: number;
  event_type: 'StakeDeposited' | 'CommitmentSubmitted' | 'UpdateRevealed' | 'StakeSlashed' | string;
  status: 'pending' | 'confirmed' | 'failed' | string;
  details: Record<string, any>;
  gas_used: number;
  timestamp: number;
}
