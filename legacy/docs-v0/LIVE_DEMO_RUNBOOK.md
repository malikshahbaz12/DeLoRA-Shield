# DeLoRA-Shield: Live Defense Demonstration Runbook

This runbook provides an end-to-end guide for executing a live capstone defense demonstration of the DeLoRA-Shield Deep Tensor Inspection (DTI) firewall.

---

## 1. Pre-Demo Service Startup

Open three terminal tabs to launch the protocol tiers:

### Terminal 1: EVM Blockchain (Foundry Anvil)
```bash
anvil --port 8545
```
*Expected: Anvil running at `http://127.0.0.1:8545` (Chain ID 31337, 10 prefunded test accounts).*

### Terminal 2: Tier 3 FastAPI Defense Daemon
```bash
python3 delora-engine/api/app.py
```
*Expected: Uvicorn running at `http://127.0.0.1:8000` with Swagger docs at `/docs`.*

### Terminal 3: Tier 4B React Security Operations Console
```bash
cd delora-dashboard
npm run dev -- --port 3000
```
*Expected: Vite development server active at `http://localhost:3000`.*

---

## 2. Step-by-Step Live Walkthrough

### Step 1: Initial Console Overview & Status Badges
1. Open Chrome/Firefox to `http://localhost:3000`.
2. Direct examiner attention to the **Global Telemetry Status Bar**:
   - `BACKEND`: `● Online (FastAPI 2.0 @ 127.0.0.1:8000)`
   - `EXECUTION`: `Local Sequential Simulation (Single Host)`
   - `CHAIN`: `Foundry Anvil (Chain 31337) Block #...`
   - `TRUST MODEL`: `Authorized Off-Chain Verifier`
3. Point out the **DeAI Model Selector** in the header (Meta LLaMA-3, Mistral-7B, DeepSeek MoE, SDXL, Whisper).

### Step 2: Injecting a Clean Baseline Round (Honest Specialists)
1. Click the **Interactive Detection Lab** tab (Tab 2).
2. Configure parameters:
   - Scenario: `Clean Benign (Honest Specialist Baseline)`
   - Node Count ($N$): `10`
   - Dirichlet $\alpha$: `0.5`
   - On-Chain Slashing: `Checked`
3. Click **Execute DTI Firewall Round**.
4. Observe the 4-step pipeline:
   - Step 1: Zero-Trust Ingestion & Float32 Canonicalization (PASS)
   - Step 2: SVD Covariance & Dynamic Marchenko-Pastur Cutoff (PASS)
   - Step 3: Temporal Cosine Momentum & Subspace Clustering (PASS)
   - Step 4: Coordinate-Wise Trimmed Mean Aggregation (PASS)
5. **Verdict**: 10 Accepted Nodes, 0 Slashed, Dominant Eigenvalue within bulk distribution.

### Step 3: Launching a Coordinated Sybil Incursion
1. In the **Interactive Detection Lab**, switch to:
   - Threat Scenario: `Coordinated Sybil (Low-Rank Subspace Collinearity)`
   - Node Count ($N$): `10`
   - Sybil Ratio: `30%` (3 Sybil nodes)
   - On-Chain Slashing: `Checked`
2. Click **Execute DTI Firewall Round**.
3. Point out the instantaneous **Dominant Eigenvalue ($\lambda_1$) Spike** and Spectral Energy Ratio ($> 25\%$).
4. The system flags 3 Sybil attackers and quarantines them.

### Step 4: Inspecting 3D Radar & Scree Visualizer
1. Switch to the **3D Security Radar** tab (Tab 0).
2. Observe the **3D WebGL PCA Scatter Plot**:
   - Green nodes (#10B981) represent honest domain specialists distributed across the parameter manifold.
   - Red nodes (#EF4444) form a tight collusive cluster along the dominant eigenvector axis.
3. Observe the **2D Scree Plot**:
   - The first singular value $\lambda_1$ spikes significantly above the dynamic MAD cutoff $\tau_{\text{MAD}}$.
4. Click on any red Sybil node to inspect its coordinates in the **Deep Node Inspector**.

### Step 5: Verifying Cryptographic Audit Preimages
1. Switch to the **Participant Audit Table** tab (Tab 1).
2. Point out:
   - Keccak-256 Preimage Verification status (`Preimage Verified`).
   - SVD Projection Score ($|U_{i, 0}|^2 \approx 0.23$ for Sybils vs $< 0.05$ for honest nodes).
   - Pairwise Cosine Collinearity ($S_{i, j} \approx 0.975$ for Sybils vs $< 0.10$ for honest nodes).
   - Exact mathematical justification text explaining the quarantine verdict.

### Step 6: Verifying On-Chain Dispute Settlement & 50/50 Burn
1. Switch to the **On-Chain Slashing Ledger** tab (Tab 4).
2. Point out the real mined transaction in the log table:
   - Transaction Hash, Block Number, and Gas Used (~91,097 gas).
   - Token Economics: 150 tokens burned to `0xdead`, 150 tokens awarded as honest bounties.
3. Click the **Integrity Certificate** button in the top header to inspect the formal cryptographic **Weight Integrity Certificate (WIC)**.

### Step 7: Automated Single-Script Demonstration
If running the entire suite without manual clicking:
```bash
./scripts/run_e2e_demo.sh
```
*Executes all five verification gates synchronously and outputs terminal confirmation.*
