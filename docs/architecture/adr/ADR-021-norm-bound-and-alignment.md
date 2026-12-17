---
title: "ADR-021: Norm bound and alignment checks in Stage 1"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
---

# ADR-021: Norm bound and alignment checks in Stage 1

**Status:** Accepted as an optional, versioned policy feature (P2-03). Off in `policies/default.yaml`
(0.3.0); on in `policies/norm_alignment.yaml` (0.4.0). Whether it becomes the default is decided
from the pre-registered held-out evaluation (`docs/results/prereg/p2-03-norm-alignment.md`).

## Context

FR-4 lists noise and sign-flip attacks. Stage 1's collusion scores (ADR-010, ADR-012) look for
clients that are unusually alike; untargeted attackers are not alike by design, and RESULTS.md
("Sanity: untargeted attacks at 40%") measured recall 0 for both. Stage 1 also normalises every
row first (ADR-003), which removes the scale of an update: an inflated update is invisible to it.

Inspection of development data (E-1 null seeds 0-2 and the seed-0 sanity rounds, 2026-12-17)
before this decision:

- Noise attackers (honest update plus N(0, 0.01^2) per entry) have robust norm z-scores near 5.1;
  the honest null maximum was 3.3.
- In this setup honest DistilBERT factor updates of one round are nearly orthogonal (median
  pairwise cosine about 0 +/- 0.1), and their cosines to the coordinator's class directions are
  both positive and negative. A negated honest update therefore lies inside the honest range of
  every direction score tried (cosine to the cohort trimmed mean, leave-one-out; cosine to the
  mean reference direction; per-class maximum and minimum cosine). Sign-flip detection by
  direction is not expected to work here; the evaluation measures it rather than assuming.

## Decision

Two checks, added after the decision rule (v1 or v2) in `stage1_spectral.decide`. Each can only
ADD a QUARANTINE with a reason string; neither clears the rule's decision, and neither produces
REJECT (REJECT means an invalid artifact, Stage 0).

1. **Norm bound** (`stage1.norm_bound`, `tau_norm_z`). z_i = (||x_i|| - median) / (1.4826 MAD)
   over the round's raw update norms (factors: ||dA||dB||; product: ||dW|| from the Gram
   diagonal). QUARANTINE if z_i > tau_norm_z. Reason `S1:NORM_BOUND z=<z>><tau>`. One-sided:
   a small update is not an attack signal on its own. Works with both representations.
2. **Alignment** (`stage1.alignment`, `tau_align_reference`, `tau_align_cohort`,
   `alignment_trim`). On unit factor rows:
   - reference alignment: cosine to the normalised mean of the coordinator's unit class
     directions (the same directions as the ADR-012 label-skew basis). The coordinator owns the
     references, so a majority of attackers cannot move them;
   - cohort alignment: cosine to the coordinate-wise trimmed mean (trim `alignment_trim` per
     end) of the OTHER clients' unit rows. Leave-one-out matters: with nearly orthogonal rows a
     client's own contribution gives about 1/sqrt(n) cosine to a mean that includes it.
   QUARANTINE if either cosine is below its threshold. Reasons `S1:REF_ALIGNMENT cos=<c><<tau>`,
   `S1:COHORT_ALIGNMENT cos=<c><<tau>`. Needs representation `factors` and class references.
3. **Thresholds** come only from null calibration on all-honest rounds:
   `python -m delora_lab.calibrate --norm-alignment --experiment e1_null --seeds 0 1 2`
   re-scores the rounds through the pipeline with an in-memory measuring policy whose checks
   cannot fire; tau_norm_z = 99th percentile + 0.02, alignment taus = 1st percentile - 0.02 (the
   ADR-010 procedure). The policy file records the method and the null statistics.
4. **Versioning** (ADR-007): new schema fields default to off; while off they are omitted from the
   canonical policy form (published hashes unchanged) and from the Stage 1 report (published
   reports and golden hashes unchanged). Enabling a check without calibrated thresholds is a
   validation error. Verdict records carry `norm_z`, `align_reference`, `align_cohort` scores only
   when computed.

## Consequences

- With the checks off, verdicts, reports and policy hashes are unchanged (tests in
  `delora-engine/tests/test_norm_alignment_p2_03.py`, golden hashes in `test_stage1_client_matrix.py`).
- Each check has a 1% null false-alarm quantile, so up to about 3% of honest clients can be
  flagged in all-honest rounds; the pre-registration bounds the increase.
- The cohort median and trimmed mean have a 50% breakdown point: at 60% noise attackers the
  median norm is an attacker's, and at any ratio sign-flippers drag the trimmed mean of the others
  away from honest clients of the same class, which can flag honest clients. The reference
  alignment does not move with the cohort. Both limits are tested and reported, not hidden.
- Stage 1 cost: one sort of the client matrix for the cohort trimmed means (all leave-one-out
  means from one sort); measured in the held-out run.

## Alternatives considered

- Norm bound in Stage 0: Stage 0 validates artifacts one at a time and has no cohort; a fixed
  absolute bound would be a guess, not a calibrated value.
- REJECT on a norm outlier: rejected, REJECT means an invalid artifact (ADR-004 family).
- Cohort alignment with the client included: biased by self-inclusion (see above).
- A per-class signed-cosine pattern for sign-flip: inspected on development data; the honest
  range covers it.

## Changelog

- 1.0.0 (2026-12-17): accepted (P2-03); thresholds from the E-1 null calibration.
