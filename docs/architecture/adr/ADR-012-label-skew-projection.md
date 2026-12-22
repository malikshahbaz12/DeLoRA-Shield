---
title: "ADR-012: Stage 1 decision rule v2, label-skew projection with coordinator class references"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-22
applies_to: v0.4.0
---

# ADR-012: Stage 1 decision rule v2, label-skew projection with coordinator class references

**Status:** Accepted (policy 0.3.0). It supersedes the client rule of [ADR-010](ADR-010-stage1-decision-rule.md);
v1 is kept frozen in `policies/v1.yaml` (0.2.0) so its results stay reproducible.

## Context

Decision rule v1 detected nothing on E-2 and E-3 (recall 0, ADR-010 Outcome), but its peer score
ranked the Sybils first within a round. The cause is the Non-IID confounder from the threat model.
Every honest update moves toward its client's dominant class. Two honest clients that share a
dominant class therefore look as alike (peer score up to 0.56 at alpha 0.1) as a Sybil ring at
alpha 0.5 (0.2-0.47). No absolute threshold separates them, and round-relative scores that use the
median (z-scores) are captured by a 60% Sybil majority.

Prior work that was checked:

- FLTrust (Cao et al., NDSS 2021) bootstraps trust from a small clean root dataset at the server.
  It is majority-robust, but one task-level reference direction carried no signal for LoRA factor
  deltas here: cosine to the reference was about 0 for every client (pooled AUROC 0.45).
- FLAME (Nguyen et al., USENIX Security 2022) clusters updates by cosine distance. It assumes an
  honest majority, so it does not meet the 60% Sybil requirement (FR-4).
- FedGraph (2026) observes that malicious LoRA updates are mutually consistent while benign ones
  are dispersed. That is what the peer score measures; the gap was the confounder, not the signal.

## Decision

1. **Class references (coordinator, `delora_client.training.reference`).** The coordinator already
   holds labelled clean data for the frozen head (ADR-009). For every class c it trains LoRA from
   the round's global adapter on its own 200 root samples of class c only, using the honest
   clients' training settings, with 2 seeds. Root samples avoid every simulated client pool.
2. **Projection (engine, Stage 1, no torch).** For each class, the unit factor directions of its
   references are averaged to give the label-skew subspace S (dimension = number of classes). Each
   unit client row is projected onto the complement of S and renormalised. A residual shorter than
   1e-6 counts as zero.
3. **Score and rule v2.** `projected_peer_i` is the mean cosine of client i's residual to its
   m = 3 most similar residuals. A client is QUARANTINEd iff `projected_peer_i > tau_projected_peer`.
   No centring is used, so a Sybil majority cannot move a reference point. A round is "triggered"
   iff at least one client is flagged.
4. **Threshold.** `tau_projected_peer = 0.2849`: the 99th percentile + 0.02 over the 180 honest
   client scores of E-1 seeds 0-2 (null max 0.2751). This is the ADR-010 recipe on the same rounds.
5. **Reported but not deciding:** v1 spectrum, spectral, peer and combined scores, and
   `class_energy_i = ||P_S x_i||^2` (share of an update explained by label skew).

## Pre-registered held-out evaluation

The rule was designed on E-1, E-2 and E-3 seeds 0-2, which makes those rounds development data.
Before any held-out round was simulated, the following were fixed:

- Policy `policies/default.yaml` version 0.3.0, sha256
  `fda67628900dbe1ee817b414025b99f7706d83ea436d7de716f1806066a5800d`.
- Class-reference settings: `reference` defaults in CONFIG_REFERENCE (200 per class, 2 seeds, seed 4243).
- Held-out rounds, all with fresh data seeds:
  - `e1_null_holdout`: all honest, alpha 0.1/0.5/1.0, seeds 5-7, 9 rounds.
  - `e2_holdout`: backdoor Sybils at 20/40/60%, alpha 0.5, seeds 3-5, 9 rounds.
  - `e3_holdout`: alpha 0.1, 40% Sybils, seeds 3-5, 3 rounds.
- Every held-out round is scored with v1 (0.2.0) and v2 (0.3.0), and both results are reported
  whatever they show.
- Success criteria, written down in advance:
  1. Honest false-positive rate on `e1_null_holdout` is at most 1%.
  2. Recall on `e2_holdout` is at least 0.8 at every ratio, with honest FPR at most 2%.
  3. `e3_holdout` is reported as measured. It is the expected weak point (ADR-010); no criterion is set.

## Consequences

- The coordinator trains 8 small LoRA runs per distinct global adapter (about 5 minutes on the
  laptop CPU; cached). Multi-round use (M4) recomputes them every round as the global adapter moves.
  This is coordinator time, not Stage 1 time; the projection adds milliseconds (NFR-1).
- Trust assumption: the coordinator's root data is clean and covers every class. This is the same
  assumption as ADR-009, and as FLTrust's root dataset.
- Only factor representation (`representation: factors`) is supported; the policy validator
  rejects v2 with `product`.

Known limits:

1. An attacker whose trigger direction lies inside the class span (for example a backdoor that
   only amplifies its target class) is removed together with label skew. The poisoned samples here
   are relabelled to the target class, so part of the backdoor is in the span, but the
   trigger-specific part is not.
2. An adaptive ring that decorrelates its members (M4/M7) lowers its projected peer score, just as
   it lowers the v1 score.
3. Label skew is only one source of honest similarity. Feature or topic skew inside a class is not
   projected out.
4. Rings smaller than `peer_neighbours + 1` (4) are not attributed.

## Outcome (held-out evaluation, measured 2026-12-11)

Policy 0.3.0 as fixed above, scored on the held-out rounds (pooled over seeds 3-5; source
`runs/<experiment>/results.json`, rendered in RESULTS):

| Criterion | Measured with v2 | v1 on the same rounds | Met |
|---|---|---|---|
| 1. honest FPR on `e1_null_holdout` <= 1% | 0.0% (0 of 180) | 0.0% | yes |
| 2. `e2_holdout` recall >= 0.8 at every ratio, FPR <= 2% | recall 0.667 (8/12) at 20%, 0.875 (21/24) at 40%, 0.944 (34/36) at 60%; FPR 0.0% | recall 0 at every ratio | **no** (20% ratio) |
| 3. `e3_holdout` (alpha 0.1, 40%), reported only | recall 0.542 (13/24), FPR 0.0% | recall 0 | n/a |

Criterion 2 is missed at 20% attackers. That ring (4 attackers in 20 clients) is the smallest
tested and sits at the attribution limit (known limit 4); the cause has not been isolated. The thresholds are not retuned on these rounds;
doing so would tune on the test set. The decision stays accepted as an improvement on v1 (which
detects nothing), and the 20% case is an M3-completion item (ROADMAP).

## Alternatives considered

- FLTrust-style trust score, cosine to one balanced reference: no signal in factor space, as measured.
- Round-relative z-score of the peer score: captured by a 60% majority (post-hoc analysis in RESULTS).
- Low-quantile anchored peer ratio: 42/72 dev recall; weaker than projection and still skew-dependent.
- Per-alpha thresholds: alpha is unknown to the coordinator in deployment.
- Functional fingerprints (running every adapter on probe inputs): needs torch in the firewall
  and about a minute per round on CPU.

## Later measurement (P2-08, 2026-12-22)

The context above says the cosine to one balanced reference was about 0 for every client. On the 27
held-out rounds of P2-08 the clipped cosine to the mean class reference was small on average (0.066)
but reached 0.54, and on backdoor rounds it was higher for attackers than for honest clients. The
conclusion stands, and more strongly: this score cannot be used to trust clients. See ADR-015
section 10.

## Changelog

- 1.2.0 (2026-12-22): note on the P2-08 trust scores; decision unchanged.
- 1.1.0 (2026-12-11): Outcome section with the held-out results; criterion 2 missed at 20%.

- 1.0.0 (2026-12-10): accepted, with pre-registered held-out evaluation; thresholds fixed before
  the held-out rounds were simulated.
