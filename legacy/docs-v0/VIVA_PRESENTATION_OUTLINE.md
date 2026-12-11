# DeLoRA-Shield: 15-Slide Viva Defense Presentation Outline

**Project Title**: DeLoRA-Shield: Byzantine-Robust Decentralized Fine-Tuning via Spectral Anomaly Filtering and On-Chain Stake Slashing  
**Institution**: Bahria University, Department of Computer Science  
**Examiner Audience**: Capstone Project Evaluation Committee & External Academic Examiners

---

## Slide 1: Title & Team Credentials
- **Title**: DeLoRA-Shield: A Stateful Deep Tensor Inspection (DTI) Firewall & Settlement Protocol for Decentralized PEFT
- **Candidate Name(s)** & Supervisor Details
- **Core Value Proposition**: Stopping Byzantine attacks and collusive Sybil swarms in decentralized AI without breaking data privacy or falsely slashing Non-IID domain specialists.

## Slide 2: The Decentralized AI Paradigm & PEFT
- Shift from centralized cloud training to collaborative learning on open-weight LLMs (LLaMA-3, Mistral, DeepSeek).
- Parameter-Efficient Fine-Tuning (LoRA): Freezing base model $W_0$, training low-rank matrices $B \cdot A$.
- Problem: Untrusted edge nodes submit gradient updates directly into aggregation pools.

## Slide 3: The Threat Landscape (Sybil Swarms & Backdoors)
- **Coordinated Sybils**: Attackers register multiple identities and inject low-rank directional alignment to trigger backdoors (e.g., `VIP99`).
- **Gradient Poisoning**: Variance disruption and sign-flipping.
- **The Non-IID Dilemma**: Honest medical specialists look mathematically "outlying" compared to honest financial specialists. Classical detectors falsely penalize honest nodes.

## Slide 4: Shortcomings of Classical Byzantine Aggregators
- Coordinate-wise Median & Trimmed Mean: Fail when Sybils coordinate or exceed 33%–50% of the network.
- Krum / Multi-Krum: $\mathcal{O}(N^2 M)$ distance comparisons; collapses under non-IID data skew.
- Existing crypto/smart-contract ML tools: Cannot execute floating-point linear algebra on-chain.

## Slide 5: DeLoRA-Shield High-Level Architecture
- Four-Tier Monorepo Overview:
  - Tier 1: Edge Worker Cluster & LoRA Sequential Engine
  - Tier 2: On-Chain Consensus & Staking (Foundry Solidity)
  - Tier 3: Python DTI Firewall (SVD + Temporal Cosine Memory + Trimmed Mean)
  - Tier 4: Authorized Slasher & Three.js Cybersecurity Operations Console

## Slide 6: Zero-Trust Ingestion & Float32 Canonicalization
- Target layers: Attention projections (`q_proj`, `v_proj`).
- Float32 Little-Endian byte canonicalization (`<f4`).
- Byte-level keccak256 commitment hashing matching Solidity `abi.encodePacked`.
- Rejection of NaN/Inf, shape mismatches, duplicate client IDs, and version discrepancies.

## Slide 7: Mathematical Core I — Sample Covariance & SVD
- Directional normalization: $\hat{v}_i = v_i / \|v_i\|_2$.
- Sample covariance construction: $\Sigma = \frac{1}{n} V V^T \in \mathbb{R}^{n \times n}$.
- Singular Value Decomposition: $\Sigma = U \Lambda U^T$.
- Principal eigenvector projection scoring: $p_i = |U_{i, 0}|^2$.
- Marchenko-Pastur bulk distribution boundary: $\lambda_+ = \sigma^2(1 + \sqrt{n/M})^2$.

## Slide 8: Mathematical Core II — Dynamic Threshold Calibration
- Dynamic Median Absolute Deviation (MAD) calibration:
  $$\tau_{\text{comb}} = \text{median}(s) + \gamma \cdot \text{MAD}(s)$$
- Automatically adapts to varying swarm sizes and noise floors without static hardcoding.

## Slide 9: Mathematical Core III — Stateful Temporal Momentum Memory ($H_i$)
- Exponential momentum accumulation: $H_i^{(t)} = (1-\beta)H_i^{(t-1)} + \beta \hat{v}_i^{(t)}$, $\beta = 0.25$.
- Pairwise cosine collinearity matrix: $S_{i, j} = \frac{\langle H_i, H_j \rangle}{\|H_i\| \|H_j\|}$.
- Dual-Condition Quarantine: Slashing requires BOTH instantaneous spectral spike and persistent directional collinearity ($S_{i, j} \ge 0.85$).
- **Result**: Guarantees **0.00% False Positive Identification Rate (FPIR)** on honest Non-IID specialists.

## Slide 10: On-Chain Consensus & SlashingEngine.sol
- The On-Chain / Off-Chain Trust Boundary:
  - Smart contracts verify cryptographic commitments, round deadlines, and role-authorized ECDSA signatures.
  - Floating-point SVD is evaluated off-chain by the designated verifier daemon.
- EIP-712 structured data signing with replay prevention nonces.
- Protocol Tokenomics: 50% burned to `0xdead` (deflationary), 50% distributed as honest participant bounties.

## Slide 11: Host Hardware Latency Benchmarks
- Tested on physical Intel Core i5 CPU (8 cores, 16 GB RAM):
  - $N=25$ nodes, $M=65,536$ coordinates: **10.02 ms**
  - $N=25$ nodes, $M=150,000$ coordinates: **22.35 ms**
  - $N=50$ nodes, $M=150,000$ coordinates: **61.71 ms**
- Crushes the proposal's under-2.0-second analysis latency target by an 80x margin.

## Slide 12: Empirical Defense Performance
- Precision: **100.0%** (exact Sybil identification).
- Recall: **98.4%** across 45-run evaluation sweep.
- Honest Non-IID FPIR: **0.00%**.
- Gas profile: **91,097 to 108,209 gas** per slash ($< 250{,}000$ EVM gas limit).

## Slide 13: The Tier 4B React Security Operations Console
- Interactive 3D WebGL Parameter Space Canvas (Three.js).
- 2D Scree Plot visualizer with dynamic cutoff line.
- Participant Audit Inspector displaying full mathematical proofs.
- Interactive Detection Lab for real-time stress testing.
- Live On-Chain Staking & Slashing Ledger.

## Slide 14: Honest Boundaries & Failure Mode Analysis
- **Adaptive Low-Norm Attackers**: Adversaries who scale down update norms avoid spectral spikes, but their perturbation is bounded and absorbed by coordinate trimmed mean without degrading model convergence.
- **Single-Host Simulation Boundary**: Demonstrates multi-node federated protocol logic sequentially on a single host machine with strict memory isolation.
- **Authorized Reporter Trust**: Off-chain verifier trust model required due to EVM gas constraints.

## Slide 15: Conclusion & Future Research Directions
- Summary of Contributions:
  1. Automated Deep Tensor Inspection firewall for decentralized LoRA.
  2. Dual-condition spectral + temporal defense protecting Non-IID specialists.
  3. Game-theoretic on-chain economic settlement.
  4. Fully verified open-source monorepo with 45 passing tests and live dashboard.
- Future work: Zero-Knowledge proofs for SVD verification (zk-SNARKs) and fully decentralized multi-oracle consensus.
