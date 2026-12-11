# ADR-004: Dynamic Anomaly Threshold Calibration via Spectrum MAD

## Context
Decentralized collaborative learning involves participant counts $N$ that vary dynamically across training epochs, along with non-IID data distributions across edge clients. Fixed numerical thresholds for anomaly detection fail because the eigenvalue spectrum $\Lambda = (\lambda_1, \dots, \lambda_n)$ of the sample covariance matrix scales dynamically with $N$, the parameter dimension $M$, and the underlying gradient variance.

## Decision
We implement a dynamic statistical threshold based on the Median Absolute Deviation (MAD) of the eigenspectrum combined with an acute energy concentration envelope:
$$\tau_{\text{dyn}} = \text{median}(\Lambda) + \gamma \cdot \max(\text{MAD}(\Lambda), \epsilon)$$
where:
- $\gamma = 3.5$ represents the anomaly confidence multiplier.
- $\epsilon = 10^{-6}$ prevents numerical zero-division underflow.
- An anomaly spike is confirmed if $\lambda_1 > \tau_{\text{dyn}}$ and the dominant eigenvalue energy ratio exceeds the baseline noise envelope $\frac{1.5}{N}$, or unconditionally if $\frac{\lambda_1}{\sum \lambda_k} \ge 0.35$.

## Consequences
- **Positive**: Self-calibrating across changing participant cluster sizes ($N \in [3, 100]$); immune to mean skewing caused by adversarial outlier eigenvalues.
- **Negative**: In batches where Sybils constitute $\ge 50\%$ of the nodes, the median itself shifts toward the malicious cluster, necessitating the secondary temporal memory defense (ADR-005).
