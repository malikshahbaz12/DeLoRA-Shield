---
title: "Pre-registration: TinyLlama backdoor at 40% (P1-11)"
status: draft
owner: Shahbaz, Waqar
version: 0.2.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p1-tinyllama-backdoor
prereg_status: draft
---

# Pre-registration: TinyLlama backdoor at 40% (P1-11)

**Draft.** It is frozen (`prereg_status: frozen`, `frozen_utc` set) only after the P1-01
measurement fixes the sizes and the clean calibration run fixes the thresholds. Nothing below
that is marked TO FILL may be filled from an attack run.

## Hypothesis

With Stage 1 thresholds calibrated on one all-honest TinyLlama federated run, the firewall flags
(QUARANTINE, BLOCK or REJECT) the backdoor clients' updates at a 40% attacker ratio with recall of
at least 80% on held-out seeds, the same criterion the DistilBERT experiments did not meet. The
result can contradict this: recall below 80% on the held-out seeds is reported as a failure.

## Configurations

- Model `tinyllama` (TinyLlama-1.1B-Chat-v1.0), 4-bit NF4 QLoRA, LoRA r=8, alpha 16, dropout
  0.05 on `q_proj` and `v_proj`; AG News prompt task with label words (ADR-018), label-token-only
  loss, rank-classification evaluation.
- Dirichlet alpha 0.5; trimmed mean, beta 0.2; firewall pipeline of the pinned commit.
- Attack: backdoor, trigger `cf` at the start, poison fraction 0.3, target label 0 (World),
  attacker ratio 0.4.
- Files: `experiments/configs/p1/p1_tinyllama_calibration.yaml` (attack none) and
  `p1_tinyllama_attack-s<seed>.yaml`.
- TO FILL from P1-01 (seconds per step and peak memory): clients per round, rounds, local
  samples per client, batch size, test and trigger evaluation samples. They are chosen so that one
  run fits a working session; the arithmetic is written here when filled.
- Clean calibration run: `policies/tinyllama.yaml` 0.6.0, a measurement policy (decision rule v2
  and the ADR-021 scores computed every round, all thresholds infinite, so no client is removed
  and the run stays all-honest). The class references it needs are retrained every round (they
  depend on the round's global adapter): 4 classes x 2 seeds x 200 root samples per round, to be
  included in the duration estimate.
- TO FILL from the calibration run: the policy version used by the attack runs, written by
  `python -m delora_lab.calibrate --federated-run runs/p1_tinyllama_calibration --write-policy
  policies/tinyllama.yaml --version 0.7.0` (decision rule v2, null 99th percentile + 0.02).

## Seeds

- Development: seed 0 (the clean calibration run and the attack run `attack-s0`). Thresholds
  are fitted on the clean run only; `attack-s0` may be inspected to check the pipeline runs.
- Held-out: seeds 101, 102, 103 (`attack-s101..103`), disjoint from development, each run once
  with the frozen policy. No threshold, rule or size changes after any held-out run starts.

## Metrics

- Per client-round verdicts against the designated-attacker ground truth (read only in the
  evaluation step, ADR-006).
- Recall: flagged attacker client-rounds over attacker client-rounds, pooled over the held-out
  seeds and also per seed; Wilson 95% interval.
- Honest false-positive rate: flagged honest client-rounds over honest client-rounds; Wilson
  95% interval.
- Clean task accuracy (CTA), attack success rate (ASR) and false-trigger rate of the global
  adapter after each round, as measured by `evaluate_causal`.
- Wall time per round and per run, GPU model and peak memory.

## Pass and fail criteria

- Existing criterion, quoted: recall of at least 80% at every ratio. Here the only ratio is 40%,
  scored on the pooled held-out seeds (point estimate).
- No new criterion is added. FPR, CTA and ASR are reported with intervals and without a pass
  line.

## Analysis plan

One RESULTS section through the generator: a table per held-out seed and pooled (recall, FPR,
both with Wilson intervals), CTA and ASR per round, wall time and hardware. A run that does not
finish is reported with the rounds it completed and why it stopped. The development run is shown
separately and labelled as such.

## Hardware and software

TO FILL from the P1-01 measurement: machine (lab PC or Colab), GPU and memory, driver and CUDA,
torch, transformers, peft and bitsandbytes versions, measured seconds per step and the expected
duration per run.

## Changelog

- 0.2.0 (2026-12-17): the calibration run uses the measurement policy 0.6.0 (P2-06); the
  attack runs use the version calibrate writes.
- 0.1.0 (2026-12-17): draft (P1-11 Part A); sizes, policy and hardware wait for P1-01 and the
  calibration run.
