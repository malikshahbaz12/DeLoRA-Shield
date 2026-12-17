---
title: "Pre-registration: TinyLlama noise and sign-flip at 40% (P2-06)"
status: draft
owner: Waqar, Shahbaz
version: 0.1.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-tinyllama-untargeted
prereg_status: draft
---

# Pre-registration: TinyLlama noise and sign-flip at 40% (P2-06)

**Draft.** It is frozen (`prereg_status: frozen`, `frozen_utc` set) only after the P1-01
measurement fixes the sizes and the clean calibration run (P1-11 H2) fixes the thresholds, and
before any run named below starts. It shares the sizes, the calibration run and the calibrated
policy with `p1-tinyllama-backdoor`; only the attacks differ.

## Hypothesis

With `policies/tinyllama.yaml` calibrated on the clean TinyLlama run (decision rule v2 plus the
ADR-021 norm bound and alignment checks, all null-calibrated), the firewall flags noise attackers
at a 40% ratio with recall of at least 80% on held-out seeds. For sign-flip the DistilBERT
development evidence (ADR-021) predicts recall well below 80%; the run measures it. Either outcome
is reported.

## Configurations

- As `p1-tinyllama-backdoor` (model, QLoRA settings, prompt task, Dirichlet alpha 0.5, trimmed
  mean beta 0.2, sizes from P1-01).
- Attacks: noise (honest training, then N(0, 0.01^2) added to every factor entry) and sign-flip
  (the negated honest delta, scale 1.0), ratio 0.4.
- Policy: the version `calibrate --write-policy` writes from the clean run, with
  `--enable-checks` (TO FILL: version and hash).
- Files: `experiments/configs/p2/p2_tinyllama_{noise,sign_flip}-s{101,102,103}.yaml`.

## Seeds

- Development: the clean calibration run (seed 0) only; no attacked TinyLlama run is used to fit
  anything.
- Held-out: seeds 101, 102, 103 per attack (6 runs), each run once with the frozen policy.

## Metrics

As `p1-tinyllama-backdoor`: per client-round verdicts against the ground truth (read only in
evaluation), recall and honest false-positive rate pooled over the held-out seeds and per seed with
Wilson 95% intervals (`delora_engine.evaluation.stats`), CTA and false-trigger rate per round,
wall time, GPU and peak memory; flags by reason (`S1:NORM_BOUND`, `S1:REF_ALIGNMENT`,
`S1:COHORT_ALIGNMENT`, `S1:SKEW_PROJECTED_PEER`).

## Pass and fail criteria

- Existing criterion, quoted: recall of at least 80% at every ratio (here 40%), per attack, on the
  pooled held-out seeds (point estimate).
- No new criterion. FPR, CTA and the reason counts are reported with intervals where applicable.

## Analysis plan

One generated RESULTS section (P2-11): per attack, a table per held-out seed and pooled, with the
criterion marked met or not met; failed or unfinished runs reported with the rounds completed.

## Hardware and software

TO FILL from the P1-01 measurement, as in `p1-tinyllama-backdoor`.

## Changelog

- 0.1.0 (2026-12-17): draft (P2-06 preparation).
