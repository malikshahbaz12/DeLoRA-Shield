---
title: "ADR-020: Bridge, chain read model and contract changes"
status: proposed
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# ADR-020: Bridge, chain read model and contract changes

**Status:** Part B (contracts) accepted 2026-12-22 and implemented (P4). Part A (bridge) proposed, final
before P5. Covers FR-9, FR-10, FR-11, NFR-4.

## Context

The contracts are an unreviewed prototype. Defects found by reading the source: the commitment
omits `chainId` and uses `encodePacked` with a string (FR-9 and A7 require
`abi.encode(roundId, sender, chainId, artifactHash, salt)`); a report with no malicious nodes
reverts; the reporter supplies the honest list that receives 50% of the slashed stake; one owner
key arbitrates appeals; payout loops are unbounded and run once per attacker; a fuzz failure for a
deleted test is cached. The API has no web3 dependency and no RPC code; client identity is
`client_id` while contracts use addresses.

## Decision

Part A. Process boundary.
1. `delora-bridge` (Web3.py, FR-11) is the only process that holds keys or talks to a chain. The
   engine and API stay keyless and RPC-free. The bridge shares the database and the API relays its
   rows to the console as it does for the worker (ADR-013).
2. Each round step is idempotent: one row per (run, round, step, client) with a unique key; the
   chain state is read before sending; every send is simulated first; confirmations are awaited;
   failures are retried with backoff and then parked; a crash resumes from stored state.
3. Only BLOCK clients are reported. QUARANTINE and REJECT are never slashed. `metricsHash` is the
   keccak256 of the canonical JSON verdict table (with attribution, policy hash and firewall
   version), which is also stored in the audit log (NFR-4: only 32-byte hashes on chain).
4. Trigger for "a round finished with verdicts" and per-run opt-in (`attach`) are fixed in P5-04
   and recorded here.
5. Data model (migration 0004): wallets, chain rounds, chain steps, chain events (unique on chain
   id, transaction hash and log index, written only after confirmations).
6. API (read only, IF-API-20): `/chain/rounds`, `/chain/rounds/{run_id}/{round_id}`,
   `/chain/slashes`; events `chain.round.updated`, `chain.slash.executed`, `chain.status.changed`.

Part B. Contract changes (stay inside FR-9 and FR-10).
1. Commitment `keccak256(abi.encode(roundId, sender, block.chainid, payloadHash, salt))`.
2. A per-round participant cap bounds every loop.
3. `proposeAnomalyReport(roundId, metricsHash, maliciousNodes, aggregatedCID)`; the reporter's
   honest list is removed; the honest set is revealed participants minus flagged ones, computed at
   execution; duplicates and non-revealed nodes are rejected.
4. Execution pools the confiscated stake of all attackers, burns 50% (rounding dust included) and
   credits the honest set in one pass. Redistribution credits internal vault balances, so it is
   already pull-style.
5. `arbiter` is separate from `owner`. If the arbiter does not resolve an appeal by a deadline the
   report is cancelled: safety over liveness, to avoid a false slash. The trade-off is that a
   flagged client can delay a slash; an appeal bond is a possible follow-up.
6. Clean rounds are finalised by the owner; empty reports are not accepted.
7. Parameter setters belong to an OpenZeppelin `TimelockController` on non-local deployments.
8. Deploy scripts write `deployments/<chainId>.json`.
9. Stake locks follow the round, not a number from the caller. The prototype's
   `withdrawStake(amount, currentRoundId)` trusted the caller's round id, so an attacker could
   withdraw right after committing and never be slashed. The vault now asks the coordinator whether
   each joined round is settled.
10. Reports have a deadline (`reportWindow`). Without one, a round nobody settles would lock stake
    for ever.
11. The links between the contracts are set once. Otherwise the vault's owner could install another
    slashing engine and take all stake.
12. The arbiter decides on the whole report, not on single clients. A partly wrong report is
    cancelled and can be corrected only in a later round.
13. **No emergency pause.** A pause on report execution and appeals was considered. A false report is
    already stopped by an upheld appeal or by the appeal deadline, and a compromised reporter can be
    replaced through the timelock. A pauser could freeze a round before it settles, which holds
    honest stake for as long as it likes and breaks the rule that every wait has an end. That is more
    trust for little gain. Remaining gap: a false report that no flagged client appeals is executed,
    so clients (in the lab, the bridge operator) must watch for reports during the dispute window.

## Consequences

- Tests: every revert path; conservation fuzz (burned plus redistributed equals confiscated);
  invariants (total staked never exceeds the vault balance, a slashed address cannot withdraw, no
  double execution); reentrancy; roles and deadlines; a gas test at the participant cap; Anvil
  integration (10 clients, 4 attackers) with duplicate-run and crash-restart checks.
- Limits to state: in the lab the bridge holds every wallet, so commit-reveal's anti-copying
  property is shown only by contract tests; the reporter is a trusted key; the verdict is a
  statistical judgement the chain records and enforces but does not verify; the token is valueless
  and the contracts are not audited.

## Alternatives considered

- Appeal bond: would make delaying appeals costly, but adds a second money flow with its own
  accounting. Follow-up, not built.
- Executing a report when the arbiter is silent: a wrong slash cannot be undone, a missed one can be
  reported again.
- Keys inside the API: breaks the keyless invariant and the console threat model.
- Verifying the verdict on chain: infeasible; heavy maths stays off chain (NFR-4).
- Graduated penalties: changes FR-10; the persistence rule and dispute window are used instead.

## Changelog

- 1.1.0 (2026-12-22): Part B accepted; B9 to B13 added (round-based locks, report window, one-shot links, whole-report arbitration, no pause).
- 1.0.0 (2026-12-17): proposed.
