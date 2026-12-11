# DeLoRA-Shield

**Byzantine-Robust Decentralized Fine-Tuning via Spectral Anomaly Filtering and On-Chain Stake Slashing**

> **Final Year Project (FYP) Capstone** — Bahria University, Islamabad (2026)  
> **Authors**: Malik Shahbaz (01-135232-040) · Muhammad Waqar (01-135232-074)  
> **Supervisor**: Engr. Syed Junaid Hussain  
> **Repository Status**: Production-Grade Prototype (Phases 1–10 Complete & Verified)

---

## 1. What Is DeLoRA-Shield?

DeLoRA-Shield is a stateful **Deep Tensor Inspection (DTI) firewall and cryptographic settlement protocol** for collaborative Parameter-Efficient Fine-Tuning (PEFT/LoRA) of open-weight foundation models (LLaMA-3, Mistral, DeepSeek). 

In decentralized collaborative learning, independent edge workers submit weight updates without sharing raw private data. This open access makes standard aggregation protocols acutely vulnerable to **coordinated Sybil backdoors** and gradient poisoning attacks. Traditional Byzantine defenses either collapse under Non-IID Dirichlet skew or falsely punish honest domain specialists.

DeLoRA-Shield solves this challenge by:
1. **Spectral Subspace Filtering**: Applying sample covariance Singular Value Decomposition (SVD) and dynamic Marchenko-Pastur bulk boundary calibration to detect low-rank collusive alignment in attention projection layers (`q_proj`, `v_proj`).
2. **LoRA Gauge Canonicalization**: Applying thin QR + rank-$r$ SVD gauge-fixing to guarantee mathematical invariance against scale shifts ($B \leftarrow cB, A \leftarrow \frac{1}{c}A$) and orthogonal rotation evasion.
3. **Temporal Cosine Momentum ($H_i^{(t)}$)**: Tracking directional momentum across successive rounds to differentiate genuine Non-IID domain specialists from colluding Sybil cliques with **0.00% False Positive Identification Rate (FPIR)**.
4. **Dynamic Enterprise Security Profiles**: Configurable `STRICT` (Military/Finance, $\beta=2.0$), `BALANCED` (Default Enterprise, $\beta=3.0$), and `PERMISSIVE` (Research, $\beta=4.5$) policies with runtime spectrum condition-number adaptation.
5. **EU AI Act Article 15 Compliance**: Automated cryptographic audit attestation generator computing RFC 6962 SHA-256 Merkle roots and tamper-proof digital integrity seals for high-risk AI regulatory compliance.
6. **On-Chain Economic Slashing**: Submitting verified anomaly reports to Solidity 0.8.24 smart contracts (`SlashingEngine.sol`, `StakingVault.sol`), enforcing a 72-hour dispute window and mathematical 50/50 token burn/bounty invariant.

---

## 2. Monorepo Architecture

```
delora-shield/
├── delora-client/              # Tier 1: Edge worker simulation & synthetic generator
│   ├── synthetic_updates.py    # Seeded scenario generators (Benign, Sybil, Noise, Sign-Flip)
│   ├── qlora_worker.py         # Sequential LoRA worker (targets: q_proj, v_proj)
│   └── tests/                  # Client-side unit & integration tests
├── delora-contracts/           # Tier 2 & 4A: Foundry Solidity smart contracts
│   ├── src/                    # StakingVault.sol, RoundCoordinator.sol, SlashingEngine.sol
│   ├── test/                   # Comprehensive Foundry test suites (15/15 passing)
│   └── script/                 # DeployLocal.s.sol broadcast script
├── delora-engine/              # Tier 3: Mathematical defense core & FastAPI orchestrator
│   ├── models.py               # Zero-trust input validation schemas
│   ├── scoring.py              # SVD covariance analysis & dynamic MAD calibration
│   ├── math/                   # svd_engine.py, temporal_memory.py, aggregator.py
│   ├── api/                    # app.py (FastAPI daemon), chain_adapter.py (Web3.py)
│   └── tests/                  # Math, scoring, API, and stress tests (36/36 passing)
├── delora-dashboard/           # Tier 4B: React 18 + Three.js cybersecurity operations console
│   ├── src/components/         # 3D Radar, Audit Table, Detection Lab, Benchmark Suite, Ledger
│   └── src/App.tsx             # 5 primary navigation tabs & Global Telemetry Status Bar
├── docs/                       # FYP thesis report, API reference, runbooks, viva guides
├── scripts/                    # run_e2e_demo.sh, profile_hardware_latency.py
├── EXPERIMENT_REGISTER.md      # Verified empirical experiment logs (EXP-001 to EXP-010)
├── IMPLEMENTATION_LOG.md       # Exact command outputs across all implementation phases
├── DECISION_REGISTER.md        # Architectural decision records (ADRs)
└── PROJECT_CONTEXT.md          # Technical overview & security invariants
```

---

## 3. Quickstart & Verified Environment

### Prerequisites
- **Linux (Ubuntu 22.04+ or Debian 12+)**
- **Python 3.11+** (Verified on Python 3.14.4)
- **Node.js v18+** & npm (Verified on Node.js v20.18.0)
- **Foundry / Forge** (Verified on Forge 1.8.5)

### One-Command Unified Operations CLI (`delora.sh`)
```bash
# Launch entire ecosystem (EVM Anvil, Smart Contracts, FastAPI Daemon, React Console)
./delora.sh start

# Execute live Red-Team vs. Blue-Team foundation model showdown
./delora.sh demo

# Run full monorepo regression suite (49 Python + 3 Foundry test suites)
./delora.sh test

# Check ecosystem health, active security policy, and Prometheus metrics
./delora.sh status

# Profile CPU hardware latency envelope across client scales
./delora.sh profile
```

### Manual Service Startup
1. **Launch EVM Blockchain (Foundry Anvil)**:
   ```bash
   anvil --port 8545
   ```
2. **Deploy Local Smart Contracts**:
   ```bash
   cd delora-contracts && forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast && cd ..
   ```
3. **Start Tier 3 FastAPI Defense Daemon**:
   ```bash
   python3 -m uvicorn api.app:app --app-dir delora-engine --host 0.0.0.0 --port 8000
   # Swagger docs available at: http://127.0.0.1:8000/docs
   # Prometheus metrics at: http://127.0.0.1:8000/metrics
   ```
4. **Launch Tier 4B React Security Operations Console**:
   ```bash
   cd delora-dashboard && npm run dev -- --port 3000
   # Console accessible at: http://localhost:3000
   ```

---

## 4. Test Verification Gates

All test suites execute against real code without mock bypasses:

### Python Full Test Suite (49/49 Passed)
```bash
pytest delora-client/tests/ delora-engine/tests/ tests/ -v
```

### Foundry Solidity Contract Suite (3/3 Passed)
```bash
cd delora-contracts && forge test -vvv
```

### Frontend Production Build (0 Errors)
```bash
cd delora-dashboard && npm run build
```

### Host Hardware Latency Profiler
```bash
python3 scripts/profile_hardware_latency.py
```
*Empirical Result on Intel Core i5 CPU*: **21.20 ms** total latency for $N=25$ nodes and $M=150{,}000$ coordinates (under the 2.0-second real-time filtering target).

---

## 5. Master Documentation Suite (`docs/`)

- **[`docs/FYP_THESIS_REPORT.md`](docs/FYP_THESIS_REPORT.md)**: Bahria University capstone thesis report covering mathematical mechanics, trust boundaries, empirical results, and verified IEEE citations.
- **[`docs/API_REFERENCE.md`](docs/API_REFERENCE.md)**: Complete REST and WebSocket API documentation.
- **[`docs/CONTRACT_SPECIFICATION.md`](docs/CONTRACT_SPECIFICATION.md)**: Solidity specifications for `StakingVault.sol`, `RoundCoordinator.sol`, and `SlashingEngine.sol`.
- **[`docs/LIVE_DEMO_RUNBOOK.md`](docs/LIVE_DEMO_RUNBOOK.md)**: Step-by-step repeatable live defense walkthrough guide.
- **[`docs/VIVA_PRESENTATION_OUTLINE.md`](docs/VIVA_PRESENTATION_OUTLINE.md)**: 15-slide defense presentation outline.
- **[`docs/VIVA_QA_PREPARATION_GUIDE.md`](docs/VIVA_QA_PREPARATION_GUIDE.md)**: 15 critical viva exam questions with comprehensive model answers.

---

## 6. Formal Verified IEEE References

1. **Hu, E. J., et al.** (2021). "LoRA: Low-Rank Adaptation of Large Language Models." *arXiv preprint arXiv:2106.09685*.
2. **McMahan, B., et al.** (2017). "Communication-Efficient Learning of Deep Networks from Decentralized Data." *AISTATS 2017*, PMLR 54:1273-1282.
3. **Blanchard, P., et al.** (2017). "Machine Learning with Adversaries: Byzantine Tolerant Gradient Descent." *NeurIPS 2017*, 30.
4. **Fung, C., et al.** (2020). "Mitigating Sybils in Federated Learning Poisoning Attacks." *IEEE TIFS*, 15, 3418-3432.
5. **Tran, B., et al.** (2018). "Spectral Signatures in Backdoor Attacks." *NeurIPS 2018*, 31.
6. **Nguyen, T. D., et al.** (2022). "FLAME: Taming Backdoors in Federated Learning." *USENIX Security 2022*, 1415-1432.

---

## 7. License & Academic Integrity
Developed as part of the Bahria University Department of Computer Science Capstone Project (2026). Open source under the MIT License.
