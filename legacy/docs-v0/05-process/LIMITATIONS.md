# DeLoRA-Shield — System Boundaries & Limitations

In accordance with academic rigor and defense standards for the Bahria University examination panel, this document outlines the fundamental theoretical, architectural, and computational limitations of the DeLoRA-Shield prototype.

---

## 1. Mathematical & Theoretical Boundaries

### 1.1 Heuristic Nature of Dynamic Cutoff Thresholds
- The spectral outlier filter uses Median Absolute Deviation (MAD) scaling:
  $$\tau_{\text{dyn}} = \text{median}(\Lambda) + \gamma \cdot \max(\text{MAD}(\Lambda), \epsilon)$$
- While this offers high empirical protection against localized spectral spikes, it remains a heuristic parameterization rather than an analytically closed-form Neyman-Pearson optimal decision rule.
- When adversarial poisoning deliberately matches the eigenvalue distribution of benign participants (e.g., low-norm stealth attacks), detection relies heavily on the subsequent coordinate-wise trimmed mean filter rather than spectral isolation alone.

### 1.2 Majority Collusion Limits (>50% Sybils)
- When Sybil attacker nodes constitute $\ge 50\%$ of the participant pool, the adversarial subspace becomes the statistical majority. Consequently, the empirical median vector $\tilde{\mu}$ and the principal eigenvector $u_1$ align with the adversarial poisoning direction rather than the true gradient trajectory.
- In this regime, additional trust anchors (such as proof-of-stake weighting or verified validation datasets) are necessary to arbitrate consensus.

---

## 2. Infrastructure & Single-Machine Simulation Boundaries

### 2.1 Concurrency & Memory Footprint
- Current prototype simulations execute sequential batch loops on a single developer workstation ($N \le 25$ nodes).
- While Float32 Little-Endian canonicalization enforces memory bounds ($M \in [50{,}000, 200{,}000]$ coordinates), high concurrency ($N \ge 100$ nodes) in production requires distributed Celery workers and Redis queue sharding to prevent out-of-memory bottlenecks.

### 2.2 IPFS Content Addressing Latency
- The prototype uses a hybrid local-cache and Pinata IPFS gateway. Real-world decentralized networks face asynchronous network partitions, content resolution timeouts, and pinning latency during the reveal window.

---

## 3. Cryptographic & On-Chain Trust Assumptions

### 3.1 Authorized Verifier / Oracle Simplification (ADR-006)
- In the prototype implementation, `SlashingEngine.sol` accepts fraud proofs signed by an authorized verifier address (`authorizedVerifier`).
- In a full production L2 settlement protocol, fraud proofs would ideally be executed via zero-knowledge validity proofs (e.g., RISC Zero zkVM proving the SVD execution) or an interactive Truebit-style dispute challenge game to eliminate single-oracle trust assumptions.

### 3.2 Ephemeral Devnet Collateral
- Tokens minted via `DeLoRAToken.sol` are devnet utility assets with zero monetary value, used strictly to enforce economic state machine transitions during local testing and demonstration.
