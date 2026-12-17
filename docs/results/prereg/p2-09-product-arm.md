---
title: "Pre-registration: product-mean SVD arm with and without the firewall (P2-09)"
status: accepted
owner: Waqar
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-09-product-arm
prereg_status: frozen
frozen_utc: 2026-12-17T18:08:00Z
---

# Pre-registration: product-mean SVD arm with and without the firewall (P2-09)

## Hypothesis

The factor-averaging audit (ADR-015, `docs/results/p2_09_factor_averaging.json`) measured that
averaging DistilBERT LoRA factors misses the mean of the honest clients' products by 22% (mean
over 15 E-1 rounds). Averaging the products and truncating to rank r removes that error but drops
the energy beyond rank r. No direction is predicted for clean accuracy; the comparison reports
CTA, ASR (backdoor), the dropped energy share and aggregation time, with and without the
firewall, next to the FedAvg and firewall + trimmed mean arms of `p2-08-baselines` on the same
rounds.

## Configurations

- Same rounds, model and settings as `p2-08-baselines` (E-2 held-out backdoor, P2-03 held-out
  noise and sign-flip; seeds 3, 4, 5; ratios 0.2, 0.4, 0.6; one round each; no new simulation).
- Arms: `product_mean_svd` (every update) and `firewall_product_mean_svd` (pipeline with
  `policies/default.yaml` 0.3.0, hash `fda67628900d`, then the product mean SVD of the ALLOWed
  updates). Rank r = 8, the adapters' rank. Not FedEx-LoRA: no residual is folded into the base
  weights (`delora_engine.aggregation.product`).
- Files: `experiments/configs/p2_09_product_backdoor.yaml`, `p2_09_product_untargeted.yaml`;
  `make p2-09-product`.

## Seeds

Held-out seeds 3, 4, 5 only; nothing is fitted.

## Metrics

Per round and arm: CTA (1,000 test samples), ASR (backdoor, 500 triggered samples), dropped
energy share, aggregation seconds and firewall seconds; recall and FPR of the firewall arm (the
same verdicts as `p2-08-baselines`). Means over seeds with percentile bootstrap 95% intervals
(10,000 resamples, seed 0).

## Pass and fail criteria

None. Descriptive comparison; no arm is called better than another beyond its intervals.

## Analysis plan

One generated table per attack and ratio, joined with the FedAvg and firewall + trimmed mean rows
of `p2-08-baselines`. A failed round is reported with the error.

## Hardware and software

Laptop, Intel i5-8250U, no GPU; two evaluations per round, 27 rounds; the measured time is
reported from the manifests.

## Changelog

- 1.0.0 (2026-12-17): frozen before any run.
