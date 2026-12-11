# DeLoRA-Shield: Byzantine-Robust Decentralized Fine-Tuning
## Project Context & Technical Architecture

### 1. System Overview
DeLoRA-Shield is a stateful Deep Tensor Inspection (DTI) firewall and cryptographic settlement protocol for collaborative/federated LoRA fine-tuning. It defends decentralized ML networks against coordinated Sybil backdoors, untargeted gradient poisoning, and sign-flipping attacks while rigorously preserving honest domain specialists under Non-IID Dirichlet distributions ($\alpha \in [0.1, 1.0]$).

### 2. Tiered Monorepo Architecture
- **Tier 1 (`delora-client/`)**: Synthetic scenario generators, adversarial threat simulator (Gaussian noise, sign-flip, scaled outlier, coordinated Sybil), and sequential QLoRA fine-tuning worker.
- **Tier 2 & 4A (`delora-contracts/`)**: Foundry Solidity ^0.8.24 smart contracts (`DeLoRAToken.sol`, `StakingVault.sol`, `RoundCoordinator.sol`, `SlashingEngine.sol`) managing collateral staking, commit-reveal phase synchronization, and 50/50 burn/bounty economic dispute slashing.
- **Tier 3 (`delora-engine/`)**: Python numerical defense core, SVD covariance eigenspectrum analysis ($\Sigma = \frac{1}{n}VV^T$), dynamic Median Absolute Deviation (MAD) outlier scoring, stateful temporal momentum memory ($H_i^{(t)}$), coordinate-wise trimmed-mean aggregator, FastAPI backend orchestrator, and Web3.py relayer adapter.
- **Tier 4B (`delora-dashboard/`)**: Enterprise cybersecurity operations console built with React 18, TypeScript, Tailwind CSS, Lucide Icons, and React Three Fiber 3D WebGL PCA radar.

### 3. Core Academic & Security Invariants
1. **Zero-Trust Ingestion**: Rejects NaN/Inf, mismatched dimensions, mixed rounds, duplicate client IDs, or $<2$ updates.
2. **Deterministic Canonicalization**: Self-attention projection layers (`q_proj`, `v_proj`) extracted exclusively; Float32 Little-Endian byte-level Keccak-256 parity with Solidity `abi.encodePacked`.
3. **Dual-Condition Non-IID Quarantine**: Nodes flagged for slashing only if they exhibit BOTH an SVD spectral projection spike and sustained cross-round directional collinearity ($S_{i, j} \ge 0.85$). Guaranteed $0.0\%$ FPIR on honest specialists.
4. **Authorized-Reporter / Oracle Trust Boundary**: EVM cannot compute floating-point SVD within gas limits; contracts verify cryptographic commitments and execute slashing upon receiving EIP-712 typed fraud proofs from authorized verifier.
5. **Zero Fabricated Metrics**: All benchmark results and tables are generated from real executed experiments.
