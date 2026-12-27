---
title: "ADR-026: Validators sign a report"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# ADR-026: Validators sign a report

**Status:** Accepted (asked for by the team on 2026-12-27; FR-9, FR-10, FR-11). Changes ADR-020 for deployments that
name validators. Without them everything works as before.

## Context

The `SlashingEngine` takes a report from one address. Whoever holds that key can have any node slashed that revealed
an update; the arbiter is the only check, and the same team may hold that key too. A decentralized system should
not rest on one judge.

## Decision

1. **A new contract, `ReportCouncil`,** is the engine's `authorizedReporter`. The four existing contracts do not
   change. It knows a fixed set of validators and a threshold of more than half of them, checks EIP-712
   signatures with OpenZeppelin's `ECDSA` and `EIP712`, wants the signers in ascending order so that nobody
   counts twice, and passes the report on. Anyone may send the transaction.
2. **Other validators need another council.** The engine's owner, the timelock, installs it in public and after its
   delay. The bridge reads the council from the engine when it connects, so it is restarted afterwards.
3. **Opt-in at deployment:** `DELORA_VALIDATORS` (addresses) and `DELORA_THRESHOLD`.
4. **A validator judges again, on its own computer** (`python -m delora_worker.validator`). It signs only when
   - the round's name on the chain is made of this run, round and a policy that its owner gave with `--policy`;
   - every file was revealed on the chain, except those the firewall rejects. It reads this from the contract;
   - its firewall gives every client the same verdict, and scores within 0.001 of the table's;
   - the accused are exactly the addresses that revealed a file which is Blocked there.
5. **Scores are compared, not hashes of tables.** Processors differ in the last digits, so an own table would have
   another hash. The validator checks the server's table against its own results and then signs that table's hash.
6. **Stage 2 is replayed from the first round.** Its memory decides who is Blocked, so a memory given by the server
   would be the server's judgement.
7. **The bridge puts a case into the shared database;** validators fetch it from the API with a key of their own,
   one kind of key for one purpose as for nodes. The bridge sends the report when enough have signed. When so
   many refuse that the threshold cannot be reached, the round ends without a report (`refused`). When the
   report window ends first, it ends as `expired`, as before.
8. **A validator is told no ground truth.** Of a round's manifest it gets the declared hashes only.
9. **A validator needs no ETH.** The bridge's reporter key pays for sending.

## What this does not solve

- **The class references come from the server.** They are made with the coordinator's own labelled texts. A server
  that gives false ones to everybody could change verdicts the same way everywhere.
- **The address of the merged model is signed without being checked.** It decides nothing about a stake.
- **A server can keep a file back.** The validator then sees a revealed hash without a file and judges the others
  without it.
- **Validators are chosen by the operator** and are neither paid nor punished. Three validators of one owner are one
  validator.
- **Whether a policy is good** is the choice of whoever passes it to `--policy`.

## Alternatives

- **Safe multisig as the reporter.** Its signers approve a transaction, but nothing makes them judge the round; its
  hosted service was not found for Arbitrum Sepolia.
- **Votes on the chain, one transaction each.** Every validator would need ETH and pay for each round.
- **Proof of the computation** (zero knowledge). Far beyond the cost and time of this project.

## Changelog

- 1.0.0 (2026-12-27): first version.
