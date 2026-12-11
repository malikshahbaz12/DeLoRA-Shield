# DeLoRA-Shield: Architecture Decision Register (ADR Index)

| ID | Title | Status | Date | Core Decision Summary |
|---|---|---|---|---|
| **ADR-001** | Monorepo Structure & Tiered Separation | Accepted | 2026-10-12 | Separates client, contracts, engine, and dashboard into explicit tiers. |
| **ADR-002** | Target Attention Projection Layers Only | Accepted | 2026-10-12 | Limits LoRA extraction to `q_proj` and `v_proj` ($M \in [50\text{k}, 200\text{k}]$) for sub-2s CPU SVD. |
| **ADR-003** | Float32 Little-Endian Encoding Parity | Accepted | 2026-10-12 | Enforces deterministic byte layout for exact Python-to-Solidity `keccak256` commitment parity. |
| **ADR-004** | Dynamic MAD Outlier Thresholding | Accepted | 2026-11-08 | Replaces static percentiles with dynamic eigenspectrum MAD scaling ($\tau_{\text{dyn}} = \text{median}(\Lambda) + \gamma \cdot \text{MAD}(\Lambda)$). |
| **ADR-005** | Dual-Condition Non-IID Quarantine | Accepted | 2026-11-08 | Requires both spectral projection spike AND connected-component collinear clustering ($S_{i, j} \ge 0.85$) to guarantee 0.0% FPIR on honest Non-IID specialists. |
| **ADR-006** | Authorized-Reporter Oracle Settlement Model | Accepted | 2026-11-08 | Off-chain verifier executes SVD and relays EIP-712 typed fraud proofs on-chain due to EVM floating-point/gas constraints. |
| **ADR-007** | Score Formula & Audit Reason Alignment | Accepted | 2026-11-08 | Aligns `score_updates` combined score formula ($\text{residual} + \text{radial}$), docstring, and human-readable audit reason string. |
| **ADR-008** | Small-Sample Guard in Coordinate Trimmed Mean | Accepted | 2026-11-08 | Reverts safely to arithmetic mean when $N - 2k < 1$ or $N \le 3$, guaranteeing at least 1 client per coordinate. |
| **ADR-009** | QR + SVD LoRA Factor Gauge-Fixing | Confirmed | 2026-11-08 | Resolves $\Delta W = B \cdot A$ scale/rotation non-uniqueness via thin QR and small $r \times r$ SVD with positive column sign canonicalization, balancing Frobenius norms ($\|\tilde{B}\|_F = \|\tilde{A}\|_F$). |
| **ADR-010** | Dual-Condition Quarantine via Temporal Cosine Buffer | Confirmed | 2026-11-08 | Enforces `QUARANTINED_MALICIOUS` vs. `NON_IID_PRESERVED` using directional momentum buffer $H_i^{(t)}$ and pairwise matrix $S_{i, j}^{(t)}$, strictly preventing false slashing on first-round spikes without directional locking. |
| **DR-004** | 50/50 Dust-Free Slashing & Wei Conservation | Confirmed | 2026-11-08 | Confiscates 100% of attacker stakes, burning 50% + division remainder dust to `0x...dEaD` and redistributing exactly $\lfloor \text{pool}/k \rfloor \times k$ to honest nodes, guaranteeing zero stranded wei. |
| **DR-005** | Missing-Reveal Non-Slashing Cooldown Policy | Confirmed | 2026-11-08 | Differentiates unrevealed commitments from poisoning attacks: applies round cooldown lock via `markUnrevealedTimeout` while preserving 100% of participant principal collateral. |
| **DR-006** | Context-Bound Canonical Serialization | Confirmed | 2026-11-08 | Binds `(clientAddress, roundId, modelVersion, canonicalPayloadHash, salt)` in both Python and Solidity `keccak256`, completely preventing cross-client copying and cross-round commitment replays. |
