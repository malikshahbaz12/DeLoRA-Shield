---
title: "Pre-registration: held-out attack attribution (P2-05)"
status: accepted
owner: Waqar, Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-05-attribution
prereg_status: frozen
frozen_utc: 2026-12-17T18:33:00Z
---

# Pre-registration: held-out attack attribution (P2-05)

Frozen after the P2-04 rules were fitted on the development seeds and written into
`policies/attribution.yaml` 0.5.0, and before `make p2-05-heldout` started. The scoring runs once.

## Hypothesis

On held-out DistilBERT rounds, the attribution rules fitted on development seeds 0 to 2 (ADR-017)
label the attackers the firewall flags with the right payload class more often than any other
class, for each of backdoor, noise and sign-flip. Development evidence (P2-03, P2-04) predicts it
holds for noise (norm z about 5 against a null maximum of 3.3, effective rank about 0.50 against
0.40 for honest clients) and for backdoor (projected peer about 0.38 against 0.09), and fails for
sign-flip, which the firewall rarely flags and whose features overlap honest ones (cosine to the
trimmed mean -0.04 against 0.09). The coordination output is predicted to call backdoor attackers
a ring more often than not (same-ring projected cosine median 0.34 against 0.11 for other pairs).

## Configurations

- DistilBERT, AG News, 20 clients, one round, LoRA r 8 on the query and value projections,
  Dirichlet alpha 0.5 (as E-2), the simulator of the pinned commit.
- Rounds re-scored, no new simulation:
  - backdoor: the E-2 held-out rounds `e2_holdout` (trigger `cf`, poison fraction 0.25,
    shared trigger, own data), ratios 0.2, 0.4, 0.6;
  - noise (sigma 0.01) and sign-flip (scale 1.0): the P2-03 held-out rounds `p2_03_heldout`,
    ratios 0.2, 0.4, 0.6.
- Policy: `policies/attribution.yaml` 0.5.0, hash `443f47095bed` = `policies/norm_alignment.yaml`
  0.4.0 plus the fitted `attribution` section (rules in ADR-017 1.1.0). The fit dropped every
  sign-flip condition, so `sign_flip_like` cannot be output: the sign-flip part of the hypothesis
  is expected to fail, and flagged sign-flip attackers will be `unknown`. Detection is unchanged by attribution
  (verdicts are identical with it on and off), so recall and FPR of these runs are those of
  policy 0.4.0.
- Files: `experiments/configs/p2_05_attr_backdoor.yaml`, `p2_05_attr_untargeted.yaml`;
  `make p2-05-heldout` runs both and then `python -m delora_lab.attribution_eval`.

## Seeds

- Development: seeds 0, 1, 2 of `e1_null`, `e2_detection` and `untargeted_dev` (the P2-04 fit).
- Held-out: seeds 3, 4, 5 (9 backdoor rounds, 18 untargeted rounds), never used to fit; the
  evaluation tool refuses development seeds.

## Metrics

All defined in `delora_engine.evaluation.attribution` (P2-05), over client-rounds:

- the confusion matrix, rows honest, backdoor, noise, sign-flip; columns none (not flagged),
  backdoor_like, noise_like, sign_flip_like, unknown. Unknown is a column, never dropped;
- per attack class: payload recall (right payload over the class), payload precision (right
  payload over the column), flag recall; honest false-positive rate; Wilson 95% intervals;
- among flagged attackers: coordination kind accuracy (ring or lone) and exact-group accuracy
  (ring id equals the true group's), Wilson 95%;
- time to first flag (one round per variant here, so 0 or never flagged), with a percentile
  bootstrap (10,000 resamples, seed 0) for the mean;
- all of it pooled and per attack and ratio.

## Pass and fail criteria

No numeric criterion exists for attribution (IMPLEMENTATION_PLAN, ADR-017) and none is added. The
hypothesis above is judged per class from the pooled matrix: it holds for a class when that
class's payload is the most frequent non-`none` column in its row. The matrix is published
whatever it shows.

## Analysis plan

One generated RESULTS section (P2-11): the pooled matrix, per-class precision and recall with
intervals, coordination accuracy, and the per attack and ratio table; each hypothesis marked held
or did not hold. Runs that fail are reported with the rounds scored.

## Hardware and software

Laptop, Intel i5-8250U, 8 threads, no GPU; Python 3.11, the locked environment of the pinned
commit. Re-scoring only, plus the class references of each round (cached when already trained by
P2-03): estimated (not yet measured) at a few minutes per round, under 2 hours in all; the measured time is reported.

## Changelog

- 1.0.0 (2026-12-17): frozen; policy 0.5.0 filled in.
- 0.1.0 (2026-12-17): draft (P2-05).
