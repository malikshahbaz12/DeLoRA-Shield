---
title: "Pre-registration: Stage 1 score ablation (P2-10)"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-10-ablation
prereg_status: frozen
frozen_utc: 2026-12-17T18:17:00Z
---

# Pre-registration: Stage 1 score ablation (P2-10)

## Hypothesis

Each Stage 1 score carries a different attack: projected peer catches the backdoor ring (ADR-012),
the norm bound catches noise (ADR-021), and no score catches sign-flip. Removing projected peer
lowers backdoor recall the most; removing the norm bound lowers noise recall the most; removing a
score never lowers the false-positive rate by more than that score's own false positives.

## Configurations

- Scores and thresholds: those of `policies/norm_alignment.yaml` 0.4.0 (hash in the manifests),
  all null-calibrated on E-1 seeds 0 to 2 (99th percentile + 0.02; alignments 1st percentile -
  0.02): peer, spectral, projected peer, norm bound (z), reference alignment, cohort alignment.
- Detectors (`delora_lab.ablation`): `all_scores` (any score fires), `without_<score>` for each
  of the six, `only_<score>` for each, and the shipped rules for reference: `rule_v1` (round
  spike AND peer AND spectral), `policy_0.3.0` (projected peer), `policy_0.4.0` (projected peer
  OR norm OR either alignment). `all_scores` is an analysis device, not a shipped policy.
- Rounds (no new simulation):
  - primary, E-2 held-out: `e2_holdout` backdoor rounds, ratios 0.2, 0.4, 0.6, alpha 0.5, seeds
    3 to 5, re-scored once with 0.4.0 (`experiments/configs/p2_10_ablation_e2h.yaml`) so that
    every score is in the report;
  - secondary: the P2-03 held-out reports already scored with 0.4.0 (`p2_03_heldout`, noise and
    sign-flip; `p2_03_null_e1` and `p2_03_null_e1h`, honest-only rounds for false alarms).
- `make p2-10-ablation` runs the re-scoring and then the analysis.

## Seeds

Held-out only (3 to 5; E-1 null 3 to 7). Nothing is fitted: every threshold was fixed by the
P2-03 calibration on seeds 0 to 2.

Disclosure: before this file was frozen, the analysis tool was smoke-tested on `p2_03_null_e1`
(already scored once under `p2-03-norm-alignment`). It showed, for the 120 honest clients of
those 6 rounds, 4 flagged by `all_scores`, 3 by `policy_0.4.0`, 0 by `policy_0.3.0`, 0 by
`only_peer` and 1 by `only_spectral`. Nothing was changed after seeing it.

## Metrics

Per (attack, ratio) cell, pooled over seeds: recall (flagged attackers over attackers) and
false-positive rate (flagged honest over honest) of every detector, Wilson 95% intervals. The
honest-only rounds give the false-positive rate alone.

## Pass and fail criteria

No new criterion. The hypothesis is judged from the point estimates and marked held or did not
hold, part by part.

## Analysis plan

One generated table per attack (rows: detectors; columns: ratios; recall and FPR with
intervals), plus the honest-only false-positive table (P2-11).

## Hardware and software

Laptop, Intel i5-8250U, no GPU. Re-scoring 9 rounds with cached class references, then an
analysis over stored reports; the measured time is in the manifests.

## Changelog

- 1.0.0 (2026-12-17): frozen before the E-2 held-out re-scoring.
