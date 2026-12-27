---
title: Related work
status: accepted
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-27
applies_to: v0.4.0
---

# Related work and how DeLoRA-Shield differs

## Parameter-efficient fine-tuning

- **LoRA**: Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models", ICLR 2022, arXiv 2106.09685. Basis of FR-1.
- **QLoRA**: Dettmers et al., "QLoRA: Efficient Finetuning of Quantized LLMs", NeurIPS 2023, arXiv 2305.14314. Used in the Colab path (I-05).
- **DistilBERT**: Sanh et al., arXiv 1910.01108 (2019). Local CPU model.

## Federated aggregation and Byzantine robustness

- **FedAvg**: McMahan et al., "Communication-Efficient Learning of Deep Networks from Decentralized Data", AISTATS 2017, arXiv 1602.05629. Baseline (I-09).
- **Krum**: Blanchard et al., "Machine Learning with Adversaries: Byzantine Tolerant Gradient Descent", NeurIPS 2017. Implemented as Multi-Krum and compared on held-out rounds (P2-08, ADR-015 section 10).
- **FLTrust**: Cao, Fang, Liu, Gong, "FLTrust: Byzantine-robust Federated Learning via Trust Bootstrapping", NDSS 2021, arXiv 2012.13995. The server keeps a small clean root dataset, trains its own update and scores clients by ReLU-clipped cosine to it; robust with 40-60% malicious clients. ADR-012 borrows the root-data idea. We measured that a single task-level reference carries no usable signal for LoRA factor deltas (ADR-012; on the P2-08 rounds the adapted score trusted backdoor attackers more than honest clients, ADR-015 section 10), so DeLoRA-Shield uses **per-class** references to remove label skew instead of scoring against one direction.
- **Coordinate-wise median and trimmed mean**: Yin et al., "Byzantine-Robust Distributed Learning: Towards Optimal Statistical Rates", ICML 2018, arXiv 1803.01498. Baselines (I-09); trimmed mean is also the final merge (FR-8).
- **Dirichlet Non-IID partitioning**: Hsu, Qi, Brown, "Measuring the Effects of Non-Identical Data Distribution for Federated Visual Classification", arXiv 1909.06335 (2019). FR-3.

## Backdoors and Sybils in federated learning

- **Backdoor FL**: Bagdasaryan et al., "How To Backdoor Federated Learning", AISTATS 2020, arXiv 1807.00459.
- **FoolsGold**: Fung, Yoon, Beschastnikh, "The Limitations of Federated Learning in Sybil Settings", RAID 2020 (earlier version: "Mitigating Sybils in Federated Learning Poisoning", arXiv 1808.04866). Uses the similarity of Sybils' historical updates; the closest idea to our peer score and temporal memory. Compared with one round of history only (P2-08), which is not the multi-round setting it was designed for. *(Replaces the unverifiable TKDE 2022 citation in the proposal, audit finding A10.)*
- **FLAME**: Nguyen et al., "FLAME: Taming Backdoors in Federated Learning", USENIX Security 2022, arXiv 2101.02281. HDBSCAN clustering of cosine distances, norm clipping and noise; the norm-bound rule (M3 completion) follows its clipping idea. Its clustering admits the majority cluster as benign, so it does not cover a 60% Sybil ring (FR-4).
- **Lifespan of FL backdoors**: "Watch Out for the Lifespan: Evaluating Backdoor Attacks Against Federated Model Adaptation", arXiv 2511.14406 (2025). Relevant to measuring ASR over rounds (V-1).
- **FedGraph**: Chen et al., "FedGraph: Defending Federated Large Language Model Fine-Tuning Against Backdoor Attacks via Graph-Based Aggregation", arXiv 2610.18430, listed at ICLR 2026 (the preprint says the ICLR 2026 workshop on Principled Design for Trustworthy AI). It builds graph-centrality fingerprints of LoRA updates. Its key observation, that malicious updates are mutually consistent while benign ones are dispersed, is what our peer score measures. It also reports that the dimensionality and entanglement of LoRA updates undermine classic anomaly detectors, which matches our ADR-010 outcome. The authors report attack success below 10%, 95.5% detection accuracy and 2.33% false alarms in their own setting; we did not run it, so these numbers and ours cannot be compared.
- **Hammer and Anvil**: Fenaux et al., "Hammer and Anvil: Toward a Theory of Backdoors in Federated Learning", arXiv 2509.08089 (version 2, May 2026). Sorts defences into outlier detection with robust aggregation, which works against updates far from the average, and removal of what remains, which works against updates close to it. A defence of one kind alone is broken by an adaptive attacker, often a single client. Stage 1 is of the first kind; ADR-022 is our version of the attacker, and it has not been measured.

## Privacy of updates

- **Text from adapter gradients**: Chen et al., "Reconstructing Training Data from Adapter-based Federated Large Language Models", The Web Conference 2026, arXiv 2601.17533. Near-perfect reconstruction (ROUGE-1/2 above 99) for GPT2-Large, BERT and Qwen2.5-7B from the gradients of low-rank adapters. The reason why "raw data never leaves the client" (NFR-2) is not a promise of privacy.
- **Privacy and robustness together**: He, Karimireddy, Jaggi, "Secure Byzantine-Robust Machine Learning", arXiv 2006.04747 (2020). Two servers that see no single update can still leave out the bad ones. Not built here; it would replace the trust in one coordinator.

## Spectral methods

- **Spectral Signatures**: Tran, Li, Madry, "Spectral Signatures in Backdoor Attacks", NeurIPS 2018, arXiv 1811.00636. Backdoored samples leave a detectable trace along the top singular vector of the representation covariance. DeLoRA-Shield applies the same intuition to client *updates* instead of samples.
- **Marchenko-Pastur law**: Marchenko and Pastur, 1967. Reference edge for i.i.d. noise spectra; reported alongside our empirical threshold.
- **Spectral Sentinel**: "Spectral Sentinel: Scalable Byzantine-Robust Decentralized Federated Learning via Sketched Random Matrix Theory on Blockchain", arXiv 2512.12617 (preprint, December 2025). Models honest non-IID gradient covariance with the Marchenko-Pastur law, flags Byzantine clients from anomalies in the spectral tail, uses Frequent Directions sketching for scale, and integrates with a blockchain. *(Audit finding A9: missing from the proposal; must be cited.)*

## How DeLoRA-Shield differs from Spectral Sentinel and FoolsGold

| Aspect | Spectral Sentinel | FoolsGold | DeLoRA-Shield |
|---|---|---|---|
| Input | full gradients (sketched) | full update history | **only the q/v LoRA adapter deltas** (whole submission inspectable, ADR-009) |
| Null model | Marchenko-Pastur bulk | none (similarity only) | **empirical null from all-honest Non-IID rounds** (MP reported as reference; clean rounds exceed it) |
| Output | robust aggregate | per-client learning-rate weights | **per-client verdicts** ALLOW / QUARANTINE / BLOCK / REJECT with an audit log |
| Non-IID safety | spectral bulk modelling | history similarity | **label-skew projection** with coordinator class references (ADR-012), plus a dual rule: one round only quarantines; BLOCK needs a persistent direction (M4) |
| Settlement | blockchain integration | none | **stake + keccak256 commit-reveal + slashing** with an evidence hash and challenge window (M5) |
| Input hardening | not the focus | not the focus | **Stage 0** schema, shape, dtype, finiteness, hash checks; pickle refused |

Novelty claim kept deliberately narrow: a LoRA-adapter-specific update firewall with a dual
spectral-plus-temporal rule for Non-IID safety and economic settlement. The spectral idea itself
is prior art and is credited above.

## Changelog

- 1.3.0 (2026-12-27): adaptive attackers and privacy of updates; the numbers that FedGraph's authors report.
- 1.2.0 (2026-12-22): Krum, FoolsGold and FLTrust entries follow the P2-08 comparison.
- 1.1.0 (2026-12-11): FLTrust; FLAME and FedGraph detail; comparison row for label-skew projection (ADR-012).
- 1.0.0 (2026-12-10): initial list; A9 (Spectral Sentinel) and A10 (FoolsGold RAID 2020) applied.
