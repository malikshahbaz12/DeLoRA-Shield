---
title: "ADR-017: Attack attribution"
status: proposed
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# ADR-017: Attack attribution

**Status:** Proposed (implementation plan P2-04; FR-14)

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

- 1.0.0 (2026-12-17): proposed.
