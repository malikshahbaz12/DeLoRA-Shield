---
title: "ADR-019: Stage 2 temporal memory"
status: proposed
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# ADR-019: Stage 2 temporal memory

**Status:** Proposed (implementation plan P3; FR-7, FR-8)

## Context

`stage2_temporal.py` is a stub: it returns Stage 1 decisions and BLOCK is never issued. Slashing
(FR-10) acts only on BLOCK, so Stage 2 is a prerequisite of the chain connection. Single-round
analysis cannot separate skewed honest clients from attackers (FR-7); held-out recall at 20%
attackers is 66.7% (RESULTS E-2), which persistence over rounds is meant to address.

## Decision

1. **Memory.** For each client keep a directional momentum
   `H_i(t) = beta H_i(t-1) + (1 - beta) x_i(t)`, keyed by stable `client_id` (ADR-005), never by
   list position (A6).
2. **BLOCK condition.** BLOCK only when Stage 1 quarantined the client this round AND
   `cos(H_i(t-1), x_i(t))` exceeds the persistence threshold for `k` consecutive rounds. Otherwise
   Stage 1's decision stands. QUARANTINE continues to exclude an update from aggregation.
3. **Which vector persists (to settle before code).** The unit direction in Stage 1's representation
   or the label-skew-projected residual (ADR-012). The residual is preferred so honest label skew
   does not look persistent; a test must justify the choice.
4. **Probation (to settle before code).** If every new identity were quarantined for `k` rounds,
   round 1 would quarantine everyone. The founding cohort (the roster present in the first round)
   is exempt; only identities that appear later are on probation, with no history to shed.
5. **State.** History is persisted with the run and with the Studio session and reloaded at the
   start of each round.
6. **Parameters.** `beta`, `k` and the persistence threshold are policy fields fitted on honest
   rounds by a documented procedure on development seeds. No invented values.
7. `IMPLEMENTED` turns True so `capabilities()` reports it. With Stage 2 disabled, behaviour is
   byte-identical to today.
8. **Merge (FR-8).** The trimmed mean runs over ALLOW updates only, in the simulator, the lab and
   Studio rounds.

## Consequences

- Tests: the momentum recurrence on a hand-computed sequence; BLOCK needs both conditions;
  probation; history reload after a restart; determinism; goldens with Stage 2 disabled; an
  end-to-end run in which a persistent ring is blocked by round `k` and a one-round honest outlier
  is not.
- A false BLOCK is a false slash once the chain is connected, so its rate with an interval is a
  required result (P3-05).

## Alternatives considered

- BLOCK on a single-round spike: the false-positive risk is higher and it breaks FR-7.
- Exponential decay without a persistence count: harder to reason about and to calibrate.

## Changelog

- 1.0.0 (2026-12-17): proposed.
