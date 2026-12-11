# ADR-005: Dual-Condition Flagging Engine for Non-IID Specialist Protection

## Context
In real-world federated learning, honest domain specialists (e.g., medical clinical notes vs. financial transaction text) naturally produce update vectors that diverge from the general population. In a pure single-round spectral filter, an honest specialist with extreme domain divergence could produce a high projection score along an atypical dimension, risking false positive slashing (FPIR > 0%).

## Decision
We enforce a mandatory **dual-condition decision gate** before any node can be marked malicious or submitted for slashing:
1. **Condition 1 (Spectral Spike)**: The update batch must exhibit a statistically dominant eigenvalue spike breaking the MAD threshold ($\lambda_1 > \tau_{\text{dyn}}$), AND the client must fall into the candidate outlier set $\mathcal{C}_{\text{spectral}}$.
2. **Condition 2 (Persistent Directional Collinearity)**: The historical momentum vectors $H_i^{(t)}$ must form a connected component of size $|C| \ge 2$ with pairwise cosine similarity $S_{i, j} \ge \tau_{\text{collinear}} = 0.85$ across consecutive rounds:
   $$H_i^{(t)} = (1 - \beta) H_i^{(t-1)} + \beta \hat{v}_i^{(t)} \quad (\beta = 0.25)$$

## Consequences
- **Positive**: Guarantees a False Positive Identification Rate (FPIR) of **0.0%** on honest domain specialists. An isolated honest specialist will never form a collusive clique with $S_{i, j} \ge 0.85$.
- **Negative**: Requires stateful persistence of historical direction vectors across rounds in off-chain verifier storage.
