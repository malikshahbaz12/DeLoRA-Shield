---
title: "Pre-registration: norm bound and alignment checks against noise and sign-flip (P2-03)"
status: active
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-03-norm-alignment
prereg_status: frozen
frozen_utc: 2026-12-17T16:44:55Z
---

# Pre-registration: norm bound and alignment checks against noise and sign-flip (P2-03)

## Hypothesis

Policy 0.4.0 (`policies/norm_alignment.yaml`: decision rule v2 plus the ADR-021 norm bound and
alignment checks) compared with policy 0.3.0 (`policies/default.yaml`, the same rule without
them) on the same rounds:

1. **Noise recall rises from 0.** Predicted from development data: at least 80% at ratios 0.2 and
   0.4; below 80% at 0.6, because the cohort median norm is then an attacker's (breakdown point).
2. **Sign-flip recall rises from 0.** This is the hypothesis the work package states. The
   development inspection (ADR-021, Context) predicts it will NOT: negated honest updates lie
   inside the honest range of every direction score. Either outcome is reported.
3. **Honest false alarms stay bounded.** On all-honest held-out rounds the honest false-positive
   rate of 0.4.0 is at most that of 0.3.0 plus 3 percentage points (three checks, each at a 1%
   null quantile).

## Configurations

DistilBERT, LoRA r=8, alpha 16 on q/v; 20 clients; one round from the frozen global model; AG News;
Dirichlet alpha 0.5 for the attacked rounds; FedAvg is not involved (detection mode). Attacks as
`sanity_untargeted`: noise (honest training, then N(0, 0.01^2) added to every delta entry) and
sign-flip (the negated honest delta, scale 1.0). Ratios 0.2, 0.4 and 0.6. Policies 0.3.0
(`fda67628900d`) and 0.4.0 (`9a18b33437ff`), thresholds of 0.4.0 calibrated on E-1 seeds 0-2
(`runs/e1_null/calibration_norm_alignment.json`): tau_norm_z 2.289, tau_align_reference
-0.3014, tau_align_cohort -0.1882. Configs: `experiments/configs/p2_03_heldout.yaml`,
`p2_03_null_e1.yaml`, `p2_03_null_e1h.yaml`; target `make p2-03-heldout`.

## Seeds

- Development (design and calibration only): E-1 null seeds 0-2 (calibration); the seed-0 noise
  and sign-flip rounds at 40% of `sanity_untargeted` (inspection). The `untargeted_dev` rounds
  (seeds 0-2, all ratios) were started before this file was frozen and are development data for
  P2-04; no threshold of policy 0.4.0 depends on them.
- Held-out attacked rounds: seeds 3, 4 and 5 (2 attacks x 3 ratios x 3 seeds = 18 rounds),
  simulated after this file was frozen.
- Held-out all-honest rounds: the existing E-1 rounds of seeds 3-4 and `e1_null_holdout` seeds
  5-7 (alpha 0.1, 0.5 and 1.0; 15 rounds, 300 client verdicts per policy), re-scored, never used
  to calibrate 0.4.0.

Each held-out round is scored once per policy; nothing is retuned after scoring.

## Metrics

Per (policy, attack, ratio), pooled over the three seeds: recall = TP / (TP + FN) of the attacker
updates (QUARANTINE, BLOCK or REJECT counts as flagged) and honest FPR = FP / (FP + TN) in the same
rounds, each with a 95% Wilson interval (`delora_engine.evaluation.stats`). Per policy on the
all-honest held-out rounds: honest FPR with a Wilson interval. For policy 0.4.0, the number of
flagged clients by reason (`S1:NORM_BOUND`, `S1:REF_ALIGNMENT`, `S1:COHORT_ALIGNMENT`,
`S1:SKEW_PROJECTED_PEER`), attackers and honest clients counted separately.

## Pass and fail criteria

- C1: noise recall of 0.4.0 at least 80% at every ratio (the existing FR-4 criterion, quoted:
  "recall of at least 80 percent at every ratio"). Reported per ratio as met or not met.
- C2: sign-flip recall of 0.4.0 at least 80% at every ratio. Reported per ratio.
- C3: pooled over ratios, recall of 0.4.0 is above that of 0.3.0, per attack ("rises from 0").
- C4: all-honest held-out FPR of 0.4.0 at most FPR of 0.3.0 + 3 percentage points (point
  estimates; intervals reported).

## Analysis plan

One generated RESULTS.md section (guarded by this pre-registration): the recall and FPR table per
(attack, ratio, policy) with intervals and C1/C2 per ratio, C3 per attack, the all-honest table
with C4, and the reason counts. Criteria that fail are reported as failed; if a run does not
finish, the section says so. Whether 0.4.0 replaces the default policy is decided after the table
exists and is recorded in ADR-021, not here.

## Hardware and software

Laptop: Intel i5-8250U (4 cores, 8 threads), no CUDA; Python 3.11; torch CPU. Code: commit
e019d4f plus the uncommitted P2-03 changes (engine checks, calibration entry point, configs); the
manifests record the commit and the dirty flag. Expected duration about 5 hours for the 18
attacked rounds (simulation about 1000 s per round, measured in e2_holdout), run in the background
after the development rounds.

## Changelog

- 1.0.0 (2026-12-17): frozen before the held-out attacked rounds were simulated.
