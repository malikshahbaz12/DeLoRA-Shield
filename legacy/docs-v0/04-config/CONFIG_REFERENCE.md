# DeLoRA-Shield Configuration Reference

This document details all configuration parameters, default values, and operational ranges for the DeLoRA-Shield framework.

---

## 1. Machine Learning & LoRA Adapter Configuration (`configs/lora_baseline.yaml`)

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model.base` | String | `"distilbert-base-uncased"` | Base classification architecture |
| `model.vocab_size` | Integer | `500` | Prototype vocabulary size |
| `model.d_model` | Integer | `256` | Hidden dimension of embedding and attention layers |
| `model.num_layers` | Integer | `4` | Transformer layer depth |
| `model.num_classes` | Integer | `4` | Classification output heads |
| `lora.r` | Integer | `8` | Low-Rank Adaptation rank dimension |
| `lora.alpha` | Integer | `16` | LoRA scaling factor ($\Delta W = \frac{\alpha}{r} B A$) |
| `lora.target_modules`| List[str] | `["q_proj", "v_proj"]` | Self-attention target projection matrices |
| `training.epochs` | Integer | `5` | Local training epochs per client |
| `training.batch_size` | Integer | `4` | Mini-batch sample size |
| `training.lr` | Float | `0.002` | AdamW learning rate |
| `training.weight_decay`| Float | `0.0001` | L2 weight regularization |

---

## 2. Deep Tensor Inspection (DTI) Mathematical Constants

| Constant | Symbol | Default Value | Mathematical Definition |
|---|---|---|---|
| Anomaly Confidence Multiplier | $\gamma$ | `3.5` | $\tau_{\text{dyn}} = \text{median}(\Lambda) + \gamma \cdot \text{MAD}(\Lambda)$ |
| Numerical Underflow Guard | $\epsilon$ | `1e-6` | Prevents zero-division when eigenspectrum is degenerate |
| Acute Energy Threshold | $\tau_{\text{energy}}$ | `0.35` | $\frac{\lambda_1}{\sum \lambda_k} > \tau_{\text{energy}}$ |
| Temporal Momentum Coefficient| $\beta$ | `0.25` | $H_i^{(t)} = (1 - \beta) H_i^{(t-1)} + \beta \hat{v}_i^{(t)}$ |
| Collinear Correlation Cutoff | $\tau_{\text{collinear}}$| `0.85` | Graph edge threshold $S_{i, j} \ge 0.85$ |
| Coordinate Trim Fraction | $\alpha_{\text{trim}}$ | `0.10` | Coordinate-wise trimmed mean fraction (10% trim per tail) |

---

## 3. Blockchain Consensus & Settlement Parameters

| Contract Parameter | Default Value | Invariant / Constraint |
|---|---|---|
| `minimumStakeAmount` | `100 * 1e18` (100 DELORA) | Required collateral to participate |
| `BURN_ADDRESS` | `0x000000000000000000000000000000000000dEaD` | 50% of slashed stake burned permanently |
| Honest Bounty Allocation | `50%` | Distributed equally among verified honest nodes |
| Slashing Gas Limit | `< 250,000 gas` | Maximum gas per slashed node execution |
