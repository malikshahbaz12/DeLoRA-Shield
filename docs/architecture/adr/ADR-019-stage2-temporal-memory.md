---
title: "ADR-019: Stage 2 temporal memory"
status: proposed
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# ADR-019: Stage 2 temporal memory

**Status:** Proposed. The design questions are resolved (1.1.0). The ADR is accepted when the
implementation and its tests are in and the parameters are fitted by the procedure in decision 6
(implementation plan P3; FR-7, FR-8).

## Context

`stage2_temporal.py` is a stub: it returns Stage 1 decisions and BLOCK is never issued. Slashing
(FR-10) acts only on BLOCK, so Stage 2 is a prerequisite of the chain connection. Single-round
analysis cannot separate skewed honest clients from attackers (FR-7); held-out recall at 20%
attackers is 66.7% (RESULTS E-2), which persistence over rounds is meant to address.

## Decision

1. **Memory.** For each client keep a directional momentum
   `H_i(t) = beta H_i(t-1) + (1 - beta) x_i(t)` with `H_i = 0` before the client's first
   observed round, keyed by stable `client_id` (ADR-005), never by list position (A6). Only
   rounds in which the client passed Stage 0 and Stage 1 ran update its memory. A round in which
   it is absent or REJECTed leaves its memory and counter unchanged.
2. **BLOCK condition.** Let `p_i(t) = cos(H_i(t-1), x_i(t))`, defined as 0 while `H_i(t-1) = 0`.
   The persistence counter is `c_i(t) = c_i(t-1) + 1` if `p_i(t) > tau_persist`, else 0.
   A client is BLOCKed in round t only when Stage 1 QUARANTINEd it in round t (any Stage 1
   reason) AND `c_i(t) >= k`. Otherwise Stage 1's decision stands. Because `p_i` is 0 in a
   client's first observed round, the earliest BLOCK is in its (k+1)-th observed round.
   QUARANTINE and BLOCK both keep an update out of aggregation. Stage 2 never turns ALLOW into
   BLOCK, and it never clears a Stage 1 QUARANTINE.
3. **Which vector persists (resolved).** `x_i(t)` is the client's unit label-skew-projected
   residual, the row Stage 1's decision rule v2 scores (ADR-012). It is not the raw unit
   direction. Honest clients that share a dominant class keep pointing into the class subspace
   round after round, so the raw direction would look persistent without any attack. The
   residual has the same parameter coordinates in every round, so cosines across rounds are
   defined. The coordinator retrains the class references from each round's global adapter, so
   the removed class subspace can move a little between rounds. That adds the same noise to
   every client's persistence and does not make label skew persistent. With the P2-02 sketch,
   `x_i(t)` is the sketched residual (fixed sketch seed). Stage 2
   therefore needs `decision_rule: v2`; the policy refuses it otherwise. The test
   `test_residual_not_raw_direction_separates_label_skew` justifies the choice: honest clients
   with a fixed class component and fresh noise are persistent in the raw direction and not in
   the residual, while a ring with a fixed residual direction is persistent in both.
4. **Probation (resolved).** The founding cohort is every identity that passes Stage 0 in the
   first round the history records. It is exempt, so round 1 does not quarantine everyone.
   An identity that first appears in a later round is on probation for its first k observed
   rounds: Stage 2 QUARANTINEs it (reason `S2:PROBATION`) whatever Stage 1 decided, so its
   updates are not aggregated. Its memory and counter build up during probation, and BLOCK
   still applies. A blocked attacker that switches to a fresh `client_id` therefore starts
   with k rounds out of the merge, and it is BLOCKed as soon as it is quarantined while
   persistent. The old identity keeps its history, which is never deleted.
5. **State (resolved).** History is per run, keyed by `client_id`. It is stored in the run
   folder as `<run>/_stage2/<policy version>-<hash8>/after-<round_id>.{json,npy}`: a JSON index
   of the founding cohort, each client's counter, rounds seen and first and last round, plus the
   sha256 of a float32 array of the memories. Round t loads the newest state before t and writes
   its own, so running a round again (a resume) gives the same result. Missing earlier state for
   a round that is not the run's first is an error, never an empty history. States older than
   the one loaded are deleted to bound disk use, so a finished run is re-scored in round order.
   Studio sessions keep the same files in their session run folder, which is the session's
   record of runs. Stage 2 runs only when the caller passes the history folder. Single-round
   experiment folders, whose "rounds" are independent conditions, never chain by accident.
6. **Parameters (resolved, procedure).** `beta`, `k` and `tau_persist` are policy fields in a
   `stage2` block, fitted only on development seeds. Procedure (`delora_lab.stage2_fit`):
   1. Use federated DistilBERT runs on development seeds 20, 21 and 22 at ratios 0, 0.2, 0.4 and
      0.6. Their setup is identical to the P2-07 `fw` arm (policy 0.3.0, E-2 backdoor, 20
      clients, alpha 0.5, 5 rounds).
   2. Re-score them offline in round order for each `beta` in {0.5, 0.7, 0.9}.
   3. For each `beta`, `tau_persist` = the 99th percentile of the honest clients' `p_i(t)` (all
      rounds t >= 1, all ratios) + 0.02, capped at 0.99. This is the same convention as every
      Stage 1 threshold.
   4. For each `beta` and k in {1, 2, 3}, count the development honest false BLOCKs and the
      attackers BLOCKed by the last round.
   5. Choose the pair with no development false BLOCK and the highest attacker BLOCK share. Break
      ties with the smaller k, then the larger beta. If no pair has zero false BLOCKs, choose the
      pair with the fewest and report it.
   No value is set by hand.
7. `IMPLEMENTED` turns True so `capabilities()` reports it. A policy without a `stage2` block
   behaves byte-identically to today, and its hash is unchanged, because the block is omitted
   from the canonical form while absent.
8. **Merge (FR-8).** The trimmed mean runs over ALLOW updates only, in the federated lab runner
   (already so since P1-07), and as the default aggregator of Studio sessions with the firewall
   on. Comparison arms keep their own aggregator.
9. **Verdict records.** With Stage 2 on, every Stage 1 client record carries `scores.persistence`
   (`p_i(t)`) and `extra.stage2` (counter, rounds seen, founding, probation). BLOCK reasons are
   `S2:PERSISTENT cos=..>tau count=c>=k`; probation is `S2:PROBATION j/k`. The console shows the
   reason strings as they are (additive).

## Consequences

- Tests: the momentum recurrence on a hand-computed sequence; BLOCK needs both conditions;
  probation; history reload after a restart; determinism; goldens with Stage 2 disabled; an
  end-to-end run in which a persistent ring is blocked by round `k` and a one-round honest outlier
  is not.
- A false BLOCK is a false slash once the chain is connected, so its rate with an interval is a
  required result (P3-05, pre-registration `p3-05-stage2`).
- Lab runs have no late joiners, so probation is exercised by tests and the Studio, not by the
  P3-05 runs.
- Stage 2 only decides between QUARANTINE and BLOCK. With the founding cohort only, the merged
  set is the same with or without it. Re-scoring the stored rounds of a run offline therefore
  gives the verdicts the run would have produced online. P3-05 relies on this.

## Alternatives considered

- BLOCK on a single-round spike: the false-positive risk is higher and it breaks FR-7.
- Exponential decay without a persistence count: harder to reason about and to calibrate.
- Raw unit direction as the memory (decision 3): honest label skew looks persistent.
- Probation for every identity in round 1: quarantines the whole first round.

## Changelog

- 1.1.0 (2026-12-22): design questions resolved: residual memory, founding cohort and probation,
  state files, fitting procedure, merge default, record fields.
- 1.0.0 (2026-12-17): proposed.
