---
title: "ADR-028: Every round is sealed on the chain"
status: accepted
owner: Waqar
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# ADR-028: Every round is sealed on the chain

**Status:** Accepted (2026-12-27; FR-9, FR-11, NFR-4). Adds to ADR-020. Contracts that are on a chain already go on
without it.

## Context

The chain learns the hash of a round's verdict table only from a report, and a report exists only when a client is to
lose its stake. For every other round the evidence is in the files and the database of the server. Whoever runs the
server can change both together and say later that an attacker was never let through, or that an honest node was kept
out. The production guide named this as open.

## Decision

1. **A new contract, `RoundSeals`,** keeps one hash per round: the keccak256 of the verdict table that a report would
   carry too. The other contracts do not change.
2. **Written once.** There is no function that changes or deletes a seal, and no owner. Only the operator of the rounds
   may write one, only for a round that was opened, and never the empty hash.
3. **The bridge seals before it acts.** As soon as a round is judged and open on the chain, and before any commitment,
   report or closing that the bridge sends. In live runs with own wallets (ADR-025) the round is open earlier, and the
   seal comes when it is judged.
4. **What was changed after the seal is not acted on.** When the table in the database no longer has the sealed hash,
   the bridge stops the round and reports nobody.
5. **Anybody can check it.** `delora-bridge verify` compares the seal with the table that the files give. Chain and
   ledger works the hash out in the reader's browser and shows the seal beside it.
6. **Optional by address.** The deployment script writes the address of `RoundSeals` with the others. Where the file
   has none, nothing is sealed, and the console says that the chain does not hold the hash. The bridge refuses to start
   when the address is no `RoundSeals`, or one that belongs to other rounds.

A seal costs 54,000 gas, a third of what opening the round costs.

## What this does not solve

- **It is the operator's own statement.** It proves that nothing was changed later, not that the firewall was run
  honestly. For a report that is the work of the validators (ADR-026). Others who anchor evidence on a chain name the
  same limit: it shows ["integrity and temporal existence, not semantic truth"](https://arxiv.org/abs/2609.04017).
- **The time before the seal.** Between the verdict and the seal lie seconds, or as long as the bridge is down. What was
  changed before is sealed as it is then, [as in every such system](https://arxiv.org/abs/2606.10625).
- **Only rounds that the bridge settles.** A run that nobody attached has no seal.
- **It is worth as much as the chain.** A chain on the operator's own computer can be started anew. It needs a public
  one.
- **The table, not the updates.** It holds the hash of every update file; the files themselves can still be lost.

## Alternatives

- **A field in `RoundCoordinator`.** It would change a contract that is tested, measured and specified.
- **Only an event.** Cheaper, but a node that keeps no old events could not answer, and nothing would keep a second,
  different event from being written.
- **One hash for many rounds (a Merkle tree),** as [OpenTimestamps](https://petertodd.org/2016/opentimestamps-announcement)
  does for files. Saves gas and needs a proof for each round. One more transaction per round is small beside the
  commitments and reveals.
- **A log of our own with chained hashes,** as Certificate Transparency keeps for certificates. It needs no gas, but
  whoever runs such a log can show different people different versions of it, so it has to be
  [treated as a trusted third party](https://www.rfc-editor.org/rfc/rfc9162.html). That is what this decision wants to
  avoid.
- **Only an address on IPFS.** The address is a hash too, but nobody can say which address was given at the time.

## Changelog

- 1.0.0 (2026-12-27): first version.
