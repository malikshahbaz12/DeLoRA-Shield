---
title: "ADR-020: Bridge, chain read model and contract changes"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-24
applies_to: v0.5.0-dev
---

# ADR-020: Bridge, chain read model and contract changes

**Status:** accepted. Part B (contracts) 2026-12-22, implemented in P4. Part A (bridge) 2026-12-24,
implemented in P5, before gate P3 had passed: no policy in use can Block a client yet, so real rounds close
without a report. Covers FR-9, FR-10, FR-11, NFR-4.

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
   version). The table is built from the round's audit lines alone and kept in the bridge's own
   table: the audit log belongs to the engine, and no other program writes to it. `delora-bridge
   verify` builds it again from the files and compares (NFR-4: only 32-byte hashes on chain).
4. **Trigger.** A round is finished when its `round_result.json` is there and agrees with its audit
   lines; it can then not change any more. **Opt-in.** A run is settled after `delora-bridge attach`,
   or by itself with `DELORA_BRIDGE_AUTO_ATTACH` (`live` or `new`; default `off`), and then only its
   rounds that finish after the bridge first saw these contracts: old results never go on a chain by
   themselves. A run that was detached by hand stays detached.
5. **Data model** (migration 0005): the deployments seen, the bridges, attachments, wallets, rounds,
   steps, events of the contracts (written only after the confirmations), published files, and the
   messages the API passes on. Everything belongs to one deployment, which is the chain id, the hash of
   the first block and the RoundCoordinator's address. So a local chain that was started anew begins an
   empty ledger, and one database can serve two networks.
6. **API** (read only, IF-API-25): `/chain/rounds`, `/chain/rounds/{run_id}/{round_id}`,
   `/chain/slashes`; events `chain.round.updated`, `chain.slash.executed`, `chain.status.changed`. It
   makes no RPC call: phases, stakes and amounts come from the confirmed events.
7. **Commitment and reveal.** Committed is the hash the client declared for its file. It is revealed only
   when the file that the firewall read has that hash; a client that sent another one is marked as
   unrevealed. The bridge computes the commitment itself, so the RPC provider never sees a salt before
   the reveal. The round's `modelVersion` is "run/round#policy hash", by which a round is found again.
8. **Keys.** The operator, the reporter and one seed for the clients' wallets, as encrypted key files.
   A client's wallet for a run is HMAC-SHA256(seed, run, client), derived when it is needed and never
   stored. A run keeps the seed it began with. The arbiter's key is not the bridge's: `resolve-appeal`
   is a command for another person's computer, needs no database, and never becomes a web address.
9. **Chains.** 31337 (Anvil) and 421614 (Arbitrum Sepolia), no others. Only on 31337 are the public
   accounts used and may the clock be moved past the windows (`DELORA_BRIDGE_FAST_FORWARD`).
10. **One bridge** works on a database at a time; a second one waits for its place. A client that was
    slashed takes no part in later rounds.
11. **Files.** By default only hashes are published. With `DELORA_BRIDGE_STORE=pinata` revealed updates
    and merged adapters go to public IPFS (Pinata, named in the proposal), safetensors only, under
    their hash; when that fails the round goes on with the hash.
12. **Rehearsal.** The slash can be shown with generated updates (`delora-bridge rehearse`), judged by
    the real firewall under a policy of its own that no real run uses, and marked Simulated.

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

- 1.2.0 (2026-12-24): Part A accepted with the decisions made while it was built (A3 to A12): trigger, opt-in, evidence, data
  model, commitment, keys, chains, files, rehearsal (P5).
- 1.1.0 (2026-12-22): Part B accepted; B9 to B13 added (round-based locks, report window, one-shot links, whole-report arbitration, no pause).
- 1.0.0 (2026-12-17): proposed.
