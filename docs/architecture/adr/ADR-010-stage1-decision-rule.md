---
title: "ADR-010: Stage 1 decision rule and threshold derivation"
status: superseded
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-010: Stage 1 decision rule and threshold derivation

**Status:** Superseded by [ADR-012](ADR-012-label-skew-projection.md) for the client rule (policy 0.3.0). The threshold
derivation recipe still applies; v1 stays frozen in `policies/v1.yaml` (0.2.0) for comparison.

## Context

FR-6 requires measured thresholds. Clean rounds have structure (a shared task direction and
label skew), so the Marchenko-Pastur edge for i.i.d. noise is not a usable alarm level: on
real all-honest DistilBERT rounds the spectral ratio was 0.093-0.188 while the MP edge is
0.051 (RESULTS, E-1). Per-client attribution is required (audit finding A4).

## Decision

**Decision rule v1.**

1. Round trigger: the round is suspicious if `lambda1 / sum(lambda) > tau_ratio`, computed on
   mean-centred, normalised factor deltas (ADR-003).
2. Client rule: inside a suspicious round, a client is QUARANTINEd only if it is high on
   **both** scores, `peer > tau_peer AND spectral > tau_spectral`. Everyone else is ALLOWed.
   The combined score `0.5 * spectral + 0.5 * peer` is kept for ranking and plots only.
3. BLOCK is never issued by Stage 1 (needs Stage 2 persistence, M4).

**Threshold derivation.** `python -m delora_lab.calibrate --experiment e1_null --seeds 0 1 2`
on 9 all-honest 20-client rounds (alpha 0.1/0.5/1.0 x seeds 0-2, 180 client scores):
threshold = 99th percentile of the null + 0.02.

| Threshold | Null max | Value (policy 0.2.0) |
|---|---|---|
| `tau_ratio` | 0.1883 | 0.2065 |
| `tau_peer` | 0.5569 | 0.5715 |
| `tau_spectral` | 0.4998 | 0.4806 |

Seeds 3-4 of E-1 (6 rounds) are held out to check the false-alarm rate (RESULTS, E-1).

**Why AND, not a threshold on the combined score.** The first version thresholded the combined
score. The synthetic test `test_sybil_ring_flagged_including_60_percent` showed that when a
ring dominates the round (60%), mean centring pushes the honest clients' centred vectors onto
the spike as well (on the opposite side), so their spectral score rises (0.34 in the test)
while their peer score does not. A combined threshold calibrated on clean rounds then
quarantined honest clients. Requiring both scores keeps them out.

## Consequences

Known limits:

1. Rings smaller than `peer_neighbours + 1` (4) are not attributed by the peer score.
2. Uncentred analysis misses small rings (the shared honest direction dominates lambda1;
   pinned down by `test_uncentred_misses_small_ring_audit_a3`).
3. An adaptive ring that decorrelates its members lowers its peer score (M4/M7).
4. The false-alarm margin at alpha 0.1 is thin: held-out null ratios reached 0.186 against
   `tau_ratio` 0.2065. M3 completion recalibrates across more seeds and alphas.
5. QUARANTINE of an honest client costs it one round's merge, never stake (no slashing without M4 persistence).

## Outcome (E-2, E-3, E-4; RESULTS)

Measured on the reduced CPU profile, the v1 rule **detects nothing**:

- E-2 (alpha 0.5, Sybil ratio 20/40/60%, 9 rounds): no round triggered, recall 0, honest FPR 0.
  Attacked rounds reach spectral ratios of 0.104-0.146, which overlap honest alpha 0.5 rounds
  (up to 0.135) and stay below `tau_ratio` 0.2065, a value set by the most skewed honest rounds
  (alpha 0.1, up to 0.188). Per-alpha thresholds would not separate them either.
- E-3 (alpha 0.1, 40%): no trigger, recall 0.
- The **scores carry the signal; the absolute thresholds do not.** The peer score ranks every
  Sybil above every honest client in 7 of 9 E-2 rounds (AUROC 1.0; worst 0.78). Sybil peer
  scores (about 0.33-0.37 in round s0 at 20%) are below honest peer scores in skewed alpha 0.1
  rounds, so no single absolute `tau_peer` works across skew levels.
- Mean centring inverts the spectral score when the ring is the majority (E-2 60%: spectral
  AUROC 0.2-0.4). Uncentred factors keep spectral AUROC at 1.0 at 40-60% (E-4).
- Untargeted noise and sign-flip attackers score *below* honest clients on both scores
  (sanity AUROC < 0.5): Stage 1's collusion scores do not cover them by design.

**Consequence for M3 completion.** A v2 rule must make the decision round-relative or
skew-conditioned while staying robust to a Sybil majority. A post-hoc robust z-score of the
peer score (RESULTS, post-hoc section) works at 20-40% but, as predicted below, is captured by a
60% majority. It was designed after seeing E-2 data, so it is **not** adopted. A v2 rule will
be designed on E-2 seeds 0-2 (now development data) and evaluated on fresh seeds and alphas
before any recall claim is made.

## Alternatives considered

- MP edge as the operational threshold: fires on every clean round.
- Per-round robust z-scores of the peer score: captured by a Sybil majority.
- Clustering (k-means/HDBSCAN): needs a cluster count or density parameter, unstable at n = 20.
- Threshold on the combined score: rejected, see above.

## Changelog

- 1.3.0 (2026-12-11): superseded by ADR-012 (decision rule v2).
- 1.2.0 (2026-12-10): recorded the E-2/E-3/E-4 outcome (v1 recall 0, ranking AUROC high); v2 requirement.
- 1.1.0 (2026-12-10): accepted with E-1 calibration; client rule changed to peer AND spectral.
- 1.0.0 (2026-12-10): proposed.
