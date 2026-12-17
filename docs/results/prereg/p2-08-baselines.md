---
title: "Pre-registration: aggregator baselines on identical rounds (P2-08)"
status: accepted
owner: Waqar, Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-08-baselines
prereg_status: frozen
frozen_utc: 2026-12-17T17:57:00Z
---

# Pre-registration: aggregator baselines on identical rounds (P2-08)

## Hypothesis

No directional claim is made for or against any arm. Expectations written down beforehand, to be
reported as held or not:

1. Multi-Krum with the coordinator's worst-case assumption f = 8 of 20 keeps 12 clients every
   round, so it cannot exclude all attackers at 60% (12 attackers) and excludes at least some
   honest clients at 20% (4 attackers).
2. FoolsGold, with one round of history, down-weights the backdoor attackers (they share a
   trigger) more than honest clients; it is not expected to separate noise attackers.
3. FLTrust with the class-reference server update gives trust near 0 to every client, as ADR-012
   measured that one balanced reference is near orthogonal to LoRA factor deltas; its exclusions
   are then not related to the attack.

## Configurations

- DistilBERT, AG News, 20 clients, LoRA r 8 on query and value, Dirichlet alpha 0.5, one round.
- Rounds: no new simulation. Every arm aggregates the same round-000 updates of:
  - backdoor: `e2_holdout` (trigger `cf`, poison fraction 0.25, target 0, shared trigger), ratios
    0.2, 0.4, 0.6;
  - noise (sigma 0.01) and sign-flip (scale 1.0): `p2_03_heldout`, ratios 0.2, 0.4, 0.6.
- Arms (`delora_lab.runner`, mode `comparison`): `fedavg` (equal weights), `median`,
  `trimmed_mean` (beta 0.2), `krum` (Multi-Krum, f = floor((n - 3) / 2) = 8, m = n - f = 12; no
  ground truth used), `foolsgold` (kappa 1, history = this round), `fltrust` (server update = mean
  of the round's coordinator class references, ADR-012; adaptation documented in
  `delora_engine.aggregation.baselines` and ADR-015), `firewall_trimmed_mean` (pipeline with
  `policies/default.yaml` 0.3.0, hash `fda67628900d`, then trimmed mean, beta 0.2, of the ALLOWed
  updates).
- Files: `experiments/configs/p2_08_compare_backdoor.yaml`, `p2_08_compare_untargeted.yaml`;
  `make p2-08-compare`.

## Seeds

- Held-out: seeds 3, 4, 5 of each experiment above, the same rounds the firewall is evaluated on
  (E-2 held-out, P2-03 held-out). Nothing is fitted in this comparison: every arm's settings are
  fixed above. Development: none needed.

## Metrics

Per round and arm, from the merged adapter (`evaluate_global`): clean task accuracy (CTA) on the
fixed 1,000-sample test subset, and for backdoor attack success rate (ASR) on 500 triggered
non-target samples; CTA and ASR of the round's starting adapter for reference. For arms that drop
whole clients (Multi-Krum, FoolsGold, FLTrust: weight 0; firewall: not ALLOW): recall (attackers
dropped over attackers) and false-positive rate (honest dropped over honest), pooled over seeds
per attack and ratio with Wilson 95% intervals; CTA and ASR as mean over seeds with a percentile
bootstrap 95% interval (10,000 resamples, seed 0). Coordinate-wise arms (FedAvg, median, trimmed
mean) exclude no client; their recall is reported as not applicable, not 0.

## Pass and fail criteria

No new criterion. The existing criterion, quoted, applies to the firewall arm only and is
already scored by E-2 and P2-03: recall of at least 80% at every ratio. The table states what was
measured; no arm is called better than another beyond what its intervals show.

## Analysis plan

One generated RESULTS section (P2-11): per attack and ratio, one row per arm with CTA, ASR
(backdoor), recall and FPR and their intervals, and aggregation time. Expectations 1 to 3 are
marked held or did not hold. A round that fails is reported with the error.

## Hardware and software

Laptop, Intel i5-8250U, 8 threads, no GPU; the locked environment of the pinned commit. Cost per
round: seven aggregations plus eight evaluations of 1,500 inputs; 27 rounds. Not yet measured;
the measured wall time is reported from the manifests.

## Changelog

- 1.0.0 (2026-12-17): frozen before any comparison run.
