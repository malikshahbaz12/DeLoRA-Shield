---
title: "ADR-017: Attack attribution"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# ADR-017: Attack attribution

**Status:** Accepted (rules frozen in `policies/attribution.yaml` 0.5.0, P2-04; held-out outcome below, pre-registration `p2-05-attribution`)

## Context

The firewall says which clients are anomalous. Operators and the defence panel also need to know
what was attempted. The FL literature separates the attack goal and type, the time and the
location of a poisoned update ("attack provenance", FLTracer, arXiv 2310.13424; read before
citing). No established classifier labels single updates as backdoor, noise or sign-flip, so this
is a new, inference-based output that must be evaluated, not assumed.

Constraints: ADR-006 (the engine never sees ground truth), ADR-007 (policies are versioned),
ADR-008 (measured results only). Scope lock: verdicts, thresholds and verdict meanings must not
change.

## Decision

1. Attribution is an additive field `extra["attribution"]` of the verdict record, computed only
   for clients flagged QUARANTINE or BLOCK:

   `{schema: 1, payload: backdoor_like | noise_like | sign_flip_like | unknown,
   coordination: {kind: ring | lone, ring_id, ring_size}, first_flagged_round,
   layers: [{layer, share}], confidence, features: {norm_z, cos_reference, cos_trimmed_mean,
   eff_rank_ratio, class_energy, projected_peer}}`.
2. Features come only from the updates and the coordinator references already held by Stage 1:
   robust norm z-score against the cohort; cosine to the coordinator reference direction and to
   the cohort trimmed-mean update; effective rank of the client's own factors per layer (from the
   exact r by r core, P2-01); projected peer score and class energy (ADR-012); pairwise cosine
   cluster membership.
3. Rules begin as written hypotheses: sign_flip_like (strongly negative cosine at a normal norm),
   noise_like (inflated norm or near-full effective rank with cosine near zero), backdoor_like
   (low effective rank, high projected peer score, class energy concentrated on one reference),
   unknown otherwise. Thresholds are fitted on development seeds only by a documented procedure,
   stored in the policy, frozen, then scored once on disjoint held-out seeds.
4. Output is evaluated as a confusion matrix over honest, backdoor, noise, sign-flip and unknown,
   with per-class precision and recall and Wilson and bootstrap intervals. `unknown` is a
   reported outcome, never silently dropped. Ground truth is read only by the evaluation module.
5. Attribution never changes a verdict, a score, a threshold or a slash. Its fields are part of
   the hashed verdict table that the bridge commits (ADR-020).

## Final rules (P2-04, 2026-12-17)

Fitted by `python -m delora_lab.attribution_fit --write-policy policies/attribution.yaml
--version 0.5.0` on development seeds 0-2 of `e1_null`, `e2_detection` and `untargeted_dev`
(36 rounds, 720 clients: 504 honest, 72 each backdoor, noise, sign-flip), base policy 0.4.0;
policy 0.5.0, hash `443f47095bed`. Procedure (in `delora_engine.evaluation.attribution`): one
Youden-J threshold per condition against every other labelled client; a condition with J below
0.5 is dropped; margins in units of 1.4826 MAD of the honest clients.

| Condition | Threshold | Youden J | Kept |
|---|---|---|---|
| noise: norm z above | 0.146 | 0.49 | no |
| noise: effective-rank ratio above | 0.467 | 1.00 | yes |
| noise: abs cosine to reference below | 0.055 | 0.52 | yes |
| sign-flip: cosine to reference below | 0.016 | 0.31 | no |
| sign-flip: cosine to trimmed mean below | 0.108 | 0.37 | no |
| sign-flip: abs norm z below | 1.684 | 0.15 | no |
| backdoor: effective-rank ratio below | 0.334 | 0.94 | yes |
| backdoor: projected peer above | 0.163 | 0.96 | yes |
| backdoor: class concentration above | 0.576 | 0.06 | no |
| ring: pairwise projected cosine above | 0.140 | 0.95 | yes |

What this means, before any held-out number:

- `sign_flip_like` can never be output: none of its conditions separates sign-flip attackers
  on the development rounds (the negated update of an honest client looks like another honest
  client in factor space). Flagged sign-flip attackers will be `unknown`.
- The norm bound does not identify noise across ratios: the robust z is relative to the round,
  and at 60% noise the median client is a noise attacker. Noise is told apart by its near-full
  effective rank instead (J = 1.0 on development rounds).
- Backdoor attribution rests on low effective rank and the projected peer score; class
  concentration does not separate (J = 0.06), contrary to the written hypothesis.
- These are development (in-sample) J values. The held-out confusion matrix is the result.

## Held-out outcome (P2-05, 2026-12-17)

Scored once on held-out seeds 3-5 (RESULTS.md, "P2-05"; 540 client-rounds, policy 0.5.0). Judged
by the pre-registered rule (a class holds when its payload is the most frequent non-`none`
column of its row):

- backdoor holds: 56 `backdoor_like`, 12 `unknown`, 4 not flagged of 72; payload recall 77.8%
  [66.9, 85.8], precision 100% [93.6, 100].
- noise holds: 24 `noise_like`, 12 `unknown`, 36 not flagged of 72; precision 100% [86.2, 100].
  Recall is 0% at ratio 0.6 because the firewall does not flag noise there (ADR-021 1.1.0).
- sign-flip fails, as predicted: 5 flagged, all `unknown`; `sign_flip_like` cannot be output.
- No honest client received a payload label: the 11 flagged honest clients are all `unknown`.
- Coordination (ring or lone) is right for 96.3% [90.9, 98.6] of the 109 flagged attackers and
  the exact group for 83.5% [75.4, 89.3]; this is over all attack types together, not backdoor
  rings alone as the hypothesis phrased it.

## Consequences

- Tests: verdicts and scores byte-identical with attribution on and off; the engine still imports
  no client or label code (existing AST test extended); determinism; per-feature and per-rule
  unit tests on synthetic adapters built with the real attacks.
- Limits to state: it is inference, not proof; small noise is not distinguishable from honest
  variation; skewed honest clients versus backdoors is the known hard case (ADR-012); an adaptive
  attacker can mimic an honest profile (ADR-019 and P3-04).

## Alternatives considered

- Learned classifier on update features: needs labelled training data from attacks the evaluation
  later uses, which risks leakage; rejected for the first version.
- Attribution only in the console from ground truth: not a firewall capability and not honest.
- Using attribution to decide verdicts: changes verdict semantics, out of scope.

## Changelog

- 1.2.0 (2026-12-17): held-out outcome (P2-05).
- 1.1.0 (2026-12-17): accepted; final rules fitted on development seeds and frozen in policy 0.5.0.
- 1.0.0 (2026-12-17): proposed.
