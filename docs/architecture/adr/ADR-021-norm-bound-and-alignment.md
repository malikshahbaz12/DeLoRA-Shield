---
title: "ADR-021: Norm bound and alignment checks in Stage 1"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# ADR-021: Norm bound and alignment checks in Stage 1

**Status:** Accepted as an optional, versioned policy feature (P2-03). Off in `policies/default.yaml`
(0.3.0); on in `policies/norm_alignment.yaml` (0.4.0). Whether it becomes the default is decided
from the pre-registered held-out evaluation (`docs/results/prereg/p2-03-norm-alignment.md`);
the decision is recorded below ("Default decision", 2026-12-18): the default stays 0.3.0.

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

## Default decision (2026-12-18, after the held-out evaluation)

Held-out result (RESULTS.md, "P2-03"; seeds 3-5, 20 clients, alpha 0.5; p2_03_heldout manifest):

- C1 not met. Noise recall of 0.4.0 is 100% at ratios 0.2 [75.8, 100] and 0.4 [86.2, 100] but 0%
  at 0.6 [0, 9.6]: the norm bound is a robust z within the round, so when attackers are the
  majority the median client is an attacker and nothing stands out.
- C2 not met. Sign-flip recall is 8.3%, 4.2% and 8.3% at the three ratios; the alignment checks
  flag about as many honest clients as attackers (reason counts: `S1:REF_ALIGNMENT` 4 attackers,
  7 honest).
- C3 met for both attacks (pooled noise 0% to 50.0%, sign-flip 0% to 6.9% [3.0, 15.2]).
- C4 met at the limit: all-honest FPR 3.0% [1.6, 5.6] (n=300) against 0.0% [0, 1.3].

Decision: `policies/default.yaml` stays 0.3.0, and 0.4.0 (`policies/norm_alignment.yaml`) stays an
opt-in, versioned policy for deployments that expect a noise minority. Reasons: the gain is
noise at minority ratios only, sign-flip is not solved, and the false-positive cost sits on the
pre-registered limit with three seeds; `experiments/gates.yaml` and the API treat rows scored with
`default.yaml` as "the firewall", so changing it would relabel earlier results. The P2-07 v3
protocol (at least five seeds) scores both policies on the same simulated rounds, which costs no
extra simulation, and the default is reconsidered from that result. Nothing was retuned after the
held-out rounds were scored.

### Ablation of the scores (P2-10, 2026-12-22)

Pre-registration `p2-10-ablation`, tables in [RESULTS.md](../../results/RESULTS.md). E-2 held-out
backdoor rounds and P2-03 held-out noise and sign-flip rounds, seeds 3 to 5:

- The norm bound and the projected peer score complement each other. The norm bound alone catches
  100%, 87.5% and 0% of the backdoor attackers at 20, 40 and 60%; the projected peer score alone
  catches 66.7%, 87.5% and 94.4%. Policy 0.4.0 catches 100%, 91.7% and 94.4%.
- The cost of 0.4.0 on the backdoor rounds is 2 of 48 honest clients at 20% and none at 40 and 60%. Both
  come from the reference alignment, which caught no backdoor attacker.
- The norm bound catches every noise attacker at 20 and 40% and none at 60%, where the attackers
  set the cohort's norm. No score catches sign-flip. The original peer score and the cohort
  alignment fired on no client in any of these rounds.

This changes no threshold and no default. The rounds are held-out, so nothing may be tuned on them.
P2-07 scores both policies on new seeds, and the default is decided from that, as stated above.

## Changelog

- 1.2.0 (2026-12-22): P2-10 ablation result; no change to thresholds or default.
- 1.1.0 (2026-12-18): held-out result and default decision (default stays 0.3.0).

- 1.0.0 (2026-12-17): accepted (P2-03); thresholds from the E-1 null calibration.
