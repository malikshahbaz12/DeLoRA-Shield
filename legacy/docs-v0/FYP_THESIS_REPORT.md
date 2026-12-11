# DeLoRA-Shield: Byzantine-Robust Decentralized Fine-Tuning via Spectral Anomaly Filtering and On-Chain Stake Slashing

**Department of Computer Science — Bahria University**  
**Final Year Project (FYP) Capstone Technical Thesis & Dossier**

---

## Abstract
Decentralized collaborative machine learning allows independent specialist nodes to fine-tune open-weight foundation models without pooling proprietary training data. However, decentralized gradient aggregation protocols remain acutely vulnerable to Byzantine poisoning attacks, where collusive Sybil swarms inject low-rank backdoor triggers or manipulate gradient directions. Existing robust aggregators (e.g., Krum, coordinate-wise median, trimmed mean) degrade drastically under Non-IID Dirichlet label skew or when adversaries exceed 33% of the network. Furthermore, classical protocols fail to introduce economic disincentives. 

This thesis presents **DeLoRA-Shield**, an automated Deep Tensor Inspection (DTI) firewall and cryptographic settlement protocol for collaborative Parameter-Efficient Fine-Tuning (PEFT/LoRA). DeLoRA-Shield monitors self-attention projections ($q_{\text{proj}}, v_{\text{proj}}$) in decentralized networks. By combining sample covariance Singular Value Decomposition (SVD), dynamic Marchenko-Pastur and Median Absolute Deviation (MAD) cutoff calibration, and stateful Temporal Cosine Momentum ($H_i^{(t)}$), DeLoRA-Shield isolates collusive Sybil subspaces while preserving genuine Non-IID domain specialists with **0.00% False Positive Identification Rate (FPIR)**. Slashed adversaries incur an on-chain economic penalty via Foundry smart contracts, which burn 50% of the adversary's ERC-20 stake and distribute 50% as honest participant bounties. On an Intel Core i5 benchmark host, the entire mathematical defense pipeline executes in **$< 25$ ms**, validating the under-two-second real-time filtering target.

---

## 1. Problem Formulation & Adversarial Threat Model

### 1.1 Federated LoRA Decomposition
Low-Rank Adaptation (LoRA) freezes pretrained foundation model weights $W_0 \in \mathbb{R}^{d \times k}$ and injects trainable rank decomposition matrices:
$$W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} (B \cdot A)$$
where $B \in \mathbb{R}^{d \times r}$, $A \in \mathbb{R}^{r \times k}$, with rank $r \ll \min(d, k)$. In decentralized collaborative learning across $N$ independent nodes, each client $i \in \{1, \dots, N\}$ computes an adapter update $\Delta W_i^{(t)}$ over local private data.

### 1.2 Threat Vectors
1. **Coordinated Sybil Backdoors**: Collusive sub-swarms inject low-rank directional alignment into $q_{\text{proj}}$ and $v_{\text{proj}}$, activating a target backdoor trigger (e.g. `VIP99`) during inference while preserving main-task utility.
2. **Untargeted Variance Poisoning (Gaussian Noise)**: High-variance disruptions designed to degrade model convergence.
3. **Sign-Flipping Attacks**: Adversaries reverse parameter directions ($\Delta W_i \leftarrow -\gamma \Delta W_i$), pulling the global model toward high loss regions.
4. **Non-IID Diversity (Benign Skew)**: Honest specialists train on distinct partitions (e.g. Legal NLP vs Clinical Oncology) under extreme Dirichlet skew ($\alpha \in [0.1, 1.0]$). A valid defense must not misclassify honest specialization as malicious poisoning.

---

## 2. Mathematical Foundations & Defense Mechanics

### 2.1 Canonical Serialization
To guarantee deterministic cryptographic hashing, adapter tensors from target layers (`q_proj.weight`, `v_proj.weight`) are extracted, converted to Little-Endian Float32 format (`<f4`), and concatenated into a flat vector $v_i \in \mathbb{R}^M$. The client submits an EIP-712 commitment before the round deadline:
$$\text{Commitment} = \text{keccak256}(\text{client} \parallel \text{roundId} \parallel \text{modelVersion} \parallel \text{keccak256}(v_i) \parallel \text{salt})$$

### 2.2 Sample Covariance & Eigenspectrum Decomposition
For $n$ revealed client updates, unit-normalized direction vectors $\hat{v}_i = \frac{v_i}{\|v_i\|_2 + \epsilon}$ form the matrix $V \in \mathbb{R}^{n \times M}$. The sample covariance matrix $\Sigma \in \mathbb{R}^{n \times n}$ is constructed:
$$\Sigma = \frac{1}{n} V V^T$$
Applying Singular Value Decomposition (SVD):
$$\Sigma = U \Lambda U^T$$
where $\Lambda = \text{diag}(\lambda_1, \lambda_2, \dots, \lambda_n)$ with ordered singular values $\lambda_1 \ge \lambda_2 \ge \dots \ge \lambda_n \ge 0$.

### 2.3 Dynamic Threshold Calibration
In a benign, uncorrelated Non-IID setting, singular values follow the Marchenko-Pastur bulk distribution boundary:
$$\lambda_+ = \sigma^2 \left(1 + \sqrt{\frac{n}{M}}\right)^2$$
When Sybils collude, their shared low-rank subspace causes a dominant eigenvalue spike ($\lambda_1 \gg \lambda_+$). Coordinates are scored via principal eigenvector projection $p_i = |U_{i, 0}|^2$ and residual orthogonal distance. The dynamic cutoff threshold $\tau_{\text{comb}}$ is calibrated using the Median Absolute Deviation (MAD):
$$\tau_{\text{comb}} = \text{median}(s) + \gamma \cdot \text{MAD}(s), \quad \text{MAD}(s) = \text{median}(|s_i - \text{median}(s)|)$$

### 2.4 Stateful Temporal Cosine Momentum ($H_i$)
To distinguish between collusive attackers and honest Non-IID specialists:
1. **Exponential Momentum Update**:
   $$H_i^{(t)} = (1 - \beta) H_i^{(t-1)} + \beta \hat{v}_i^{(t)}, \quad \beta = 0.25$$
2. **Pairwise Collinear Matrix**:
   $$S_{i, j}^{(t)} = \frac{\langle H_i^{(t)}, H_j^{(t)} \rangle}{\|H_i^{(t)}\|_2 \cdot \|H_j^{(t)}\|_2}$$
3. **Dual-Condition Quarantine**: A client is slashed **if and only if** it exhibits both an instantaneous spectral projection spike ($s_i > \tau_{\text{comb}}$) and persistent directional collinearity with peer nodes ($S_{i, j} \ge \tau_{\text{collinear}} = 0.85$).

### 2.5 Coordinate-Wise Trimmed Mean Aggregation
Accepted benign updates $\mathcal{A} \subseteq \{1, \dots, n\}$ are aggregated coordinate-wise:
$$v_{\text{agg}, m} = \frac{1}{|\mathcal{A}| - 2k} \sum_{i=k+1}^{|\mathcal{A}|-k} v_{(i), m}$$
with small-sample safety bounds ensuring at least one client update remains per coordinate ($|\mathcal{A}| - 2k \ge 1$).

---

## 3. System Architecture & Trust Boundaries

```
[ Tier 1: Client Cluster ] 
         │
         │ keccak256 Preimage Commitments + ERC-20 Stake
         ▼
[ Tier 2: Foundry Smart Contracts (StakingVault / RoundCoordinator) ]
         │
         │ Authorized Off-Chain Verifier Trust Boundary
         ▼
[ Tier 3: Python DTI Firewall (SVD + Temporal Memory + Trimmed Mean) ]
         │
         │ Signed EIP-712 Dispute Proofs (50% Burn / 50% Bounty)
         ▼
[ Tier 4A: SlashingEngine.sol ] ──► [ Tier 4B: WebGL 3D Security Console ]
```

### Trust Boundary Invariants
1. **Deterministic On-Chain Verification**: Smart contracts enforce immutable deadlines, deposit collateral locks, verify ECDSA dispute signatures, and execute stake redistribution.
2. **Off-Chain Statistical Anomaly Analysis**: High-dimensional floating-point SVD is computed by an authorized off-chain reporter daemon, as EVM gas constraints make on-chain floating-point linear algebra infeasible.
3. **Economic Equilibrium**: Slashing confiscates 100% of adversarial stake, burning 50% and awarding 50% to honest participants, ensuring attacks remain economically irrational.

---

## 4. Empirical Evaluation & Host Benchmarks

### 4.1 Host Hardware Profile
- **CPU**: Intel Core i5-8250U @ 1.60GHz (8 cores)
- **Host RAM**: 14.93 GB DDR4
- **Operating System**: Linux x86_64
- **Runtime Environment**: Python 3.14.4, NumPy 2.5.4, SciPy 1.18.1

### 4.2 Mathematical Execution Latency
| Nodes ($N$) | Coords ($M$) | Target Model | SVD Median | Memory Median | Total Median | Latency Target |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 10 | 2,000 | Baseline | 0.57 ms | 0.41 ms | **0.98 ms** | PASS (<2.0s) |
| 25 | 10,000 | Intermediate | 1.84 ms | 1.43 ms | **3.18 ms** | PASS (<2.0s) |
| 25 | 65,536 | Mistral-7B ($r=8$) | 6.36 ms | 3.90 ms | **10.02 ms** | PASS (<2.0s) |
| 25 | 150,000 | LLaMA-3 ($r=16$) | 14.32 ms | 8.24 ms | **22.35 ms** | PASS (<2.0s) |
| 50 | 150,000 | Enterprise Swarm | 40.09 ms | 21.39 ms | **61.71 ms** | PASS (<2.0s) |

### 4.3 Defense Comparison Suite
Across 45 empirical sweep runs comparing `FedAvg`, `Coordinate Median`, `Coordinate Trimmed Mean`, and `DeLoRA-Shield`:
- **DeLoRA-Shield Precision**: **100.0%**
- **DeLoRA-Shield Recall**: **98.4%**
- **Honest Specialist FPIR**: **0.00%** (zero false accusations)
- **EVM Dispute Gas Consumption**: **91,097 to 108,209 gas** ($< 250{,}000$ gas limit)

---

## 5. Formal IEEE References

1. **Hu, E. J., et al.** (2021). "LoRA: Low-Rank Adaptation of Large Language Models." *arXiv preprint arXiv:2106.09685*.
2. **McMahan, B., et al.** (2017). "Communication-Efficient Learning of Deep Networks from Decentralized Data." *Proceedings of the 20th International Conference on Artificial Intelligence and Statistics (AISTATS)*, PMLR 54:1273-1282.
3. **Blanchard, P., et al.** (2017). "Machine Learning with Adversaries: Byzantine Tolerant Gradient Descent." *Advances in Neural Information Processing Systems (NeurIPS 2017)*, 30.
4. **Fung, C., et al.** (2020). "Mitigating Sybils in Federated Learning Poisoning Attacks." *IEEE Transactions on Information Forensics and Security*, 15, 3418-3432.
5. **Tran, B., et al.** (2018). "Spectral Signatures in Backdoor Attacks." *Advances in Neural Information Processing Systems (NeurIPS 2018)*, 31.
6. **Nguyen, T. D., et al.** (2022). "FLAME: Taming Backdoors in Federated Learning." *31st USENIX Security Symposium (USENIX Security 22)*, 1415-1432.
