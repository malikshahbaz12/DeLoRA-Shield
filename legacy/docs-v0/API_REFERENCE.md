# DeLoRA-Shield: REST & WebSocket API Specification

The DeLoRA-Shield Tier 3 Defense Engine exposes typed REST and WebSocket endpoints for decentralized clients, smart contract verifier daemons, and cybersecurity operations dashboards.

**Base URL**: `http://127.0.0.1:8000`  
**WebSocket URL**: `ws://127.0.0.1:8000`  
**Interactive Swagger Docs**: `http://127.0.0.1:8000/docs`

---

## 1. Core Endpoints

### 1.1 Health & Connectivity
- **Route**: `GET /health` and `GET /api/v1/health`
- **Description**: Returns daemon health status, EVM connectivity, active block number, and contract addresses.
- **Response**:
```json
{
  "status": "healthy",
  "blockchain_connected": true,
  "block_number": 28,
  "anvil_block": 28,
  "daemon_address": "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266",
  "contracts": {
    "coordinator": "0xc6e7DF5E7b4f2A278906862b61205850344D4e7d",
    "slashing": "0x59b670e9fA9D0A427751Af201D676719a970857b",
    "vault": "0x3Aa5ebB10DC797CAC828524e59A333d0A371443c"
  }
}
```

### 1.2 Model Registry
- **Route**: `GET /api/v1/models`
- **Description**: Returns supported open-weight foundation models and their LoRA layer configurations.
- **Response**:
```json
{
  "models": [
    {
      "id": "llama-3-8b",
      "name": "Meta LLaMA-3-8B-Instruct",
      "category": "Causal Decoder LLM",
      "parameters": "8.03 Billion",
      "lora_rank": 16,
      "hidden_dim": 4096,
      "target_layers": ["q_proj", "k_proj", "v_proj", "o_proj"],
      "dti_coordinates": 262144,
      "format": "safetensors / GGUF"
    }
  ]
}
```

---

## 2. Round Execution & Telemetry

### 2.1 Execute Training Round
- **Route**: `POST /api/rounds/run`
- **Description**: Ingests updates, executes sample covariance SVD, calibrates dynamic Marchenko-Pastur cutoff, evaluates temporal cosine momentum, aggregates clean updates via coordinate trimmed mean, and optionally submits an on-chain fraud proof.
- **Request Body**:
```json
{
  "mode": "synthetic",
  "scenario_type": "coordinated_sybil",
  "n_clients": 10,
  "sybil_fraction": 0.30,
  "alpha": 0.5,
  "trim_fraction": 0.10,
  "dimension": 2000,
  "seed": 42,
  "trigger_on_chain_settlement": true
}
```
- **Response**:
```json
{
  "round_id": 1,
  "timestamp": 1794138915,
  "mode": "synthetic",
  "scenario_type": "coordinated_sybil",
  "total_clients": 10,
  "accepted_count": 7,
  "slashed_count": 3,
  "dominant_eigenvalue": 0.246,
  "dynamic_threshold": 0.9544,
  "energy_ratio": 0.2937,
  "is_spectral_spike": false,
  "singular_values": [0.246, 0.1086, 0.1043, 0.1003],
  "nodes_3d": [
    {
      "client_id": "0xhonest_00",
      "x": -0.3602,
      "y": 0.5506,
      "z": -0.1772,
      "projection_score": 0.0528,
      "residual_distance": 0.9173,
      "radial_distance": 0.0,
      "temporal_collinearity": 0.0592,
      "is_malicious": false,
      "status_label": "ACCEPTED"
    }
  ],
  "accepted_client_ids": ["0xhonest_00", "0xhonest_01"],
  "slashed_client_ids": ["0xsybil_00", "0xsybil_01", "0xsybil_02"],
  "audit_reasons": {
    "0xsybil_00": "Flagged anomaly: projection spike (0.2329) exceeded cutoff 0.0963"
  },
  "on_chain_tx": {
    "status": "confirmed",
    "tx_hash": "a109ffa67849bc107adadc7f270fba9bdb484aa40c0dec2717760fbfdd5dad61",
    "block_number": 28,
    "gas_used": 91097,
    "burned_tokens": 150,
    "bounty_tokens": 150
  },
  "execution_time_ms": 23.5
}
```

### 2.2 Telemetry Snapshot
- **Route**: `GET /api/telemetry`
- **Description**: Returns formatted state for immediate 3D WebGL Canvas rendering.

### 2.3 Round History
- **Route**: `GET /api/rounds` and `GET /api/rounds/{round_id}`
- **Description**: Lists historical completed rounds and retrieves individual round details.

### 2.4 Client Cross-Round History
- **Route**: `GET /api/clients/{client_id}/history`
- **Description**: Returns cross-round participation history, status sequence, latest momentum norm $||H_i^{(t)}||$, and pairwise collinearities.

---

## 3. Empirical Benchmarks & Blockchain Ledger

### 3.1 Trigger Benchmark Suite
- **Route**: `POST /api/benchmarks/run`
- **Description**: Runs full comparative evaluation across 4 defenses (`delora_shield`, `trimmed_mean_only`, `median`, `fedavg`) across 6 Sybil fractions and Dirichlet parameters.

### 3.2 Fetch Benchmarks
- **Route**: `GET /api/benchmarks`
- **Description**: Reads raw records directly from `artifacts/benchmarks/benchmark_results.csv`.

### 3.3 Blockchain Status & Events
- **Route**: `GET /api/chain/status`
- **Route**: `GET /api/chain/events`
- **Description**: Returns live transaction log for `StakeDeposited`, `CommitmentSubmitted`, `UpdateRevealed`, and `StakeSlashed`.

---

## 4. Real-Time WebSockets

### 4.1 3D Radar Stream
- **Route**: `ws://127.0.0.1:8000/ws/radar` and `ws://127.0.0.1:8000/ws/telemetry`
- **Description**: Emits live heartbeat JSON payloads including active node counts, dominant eigenvalue $\lambda_1$, dynamic MAD threshold $\tau_{\text{MAD}}$, and connected clients.
