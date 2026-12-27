---
title: Smart contracts
status: living
owner: Waqar
version: 1.3.0
last_updated: 2026-12-27
applies_to: v0.5.0-dev
---

# Smart contracts

Specification of `delora-contracts/` (FR-9, FR-10, NFR-4; decisions in
[ADR-020](adr/ADR-020-bridge-and-contract-changes.md) Part B). **The contracts are not audited. The
token is a testnet token without value. Do not deploy them where real value is at stake.**

Five contracts: `DeLoRAToken` (ERC-20 stake token), `StakingVault` (holds and slashes stake),
`RoundCoordinator` (rounds and commit-reveal), `SlashingEngine` (reports, appeals, execution),
`RoundSeals` (the hash of every round's verdicts, [ADR-028](adr/ADR-028-round-seals.md)).
A sixth, `ReportCouncil`, is optional: it stands in the reporter's place and needs the signatures of several
validators ([ADR-026](adr/ADR-026-validators.md)).
OpenZeppelin Contracts 5.0.2 and forge-std 1.9.7 are vendored in `delora-contracts/lib/`; no
`forge install` is needed.

## What the chain proves and what it does not

| Statement | On chain |
|---|---|
| A client committed to one artifact hash before anyone revealed | proved by commit-reveal |
| The commitment belongs to this client, round and chain | proved (all are inside the hash) |
| The slashed stake was split as FR-10 says, to the wei | proved and tested |
| Every flagged client had revealed in the round | proved |
| The verdicts of a round were not changed after its seal | proved: the seal is written once, and anybody can compare the table with it |
| The revealed hash is the hash of the file the firewall scored | **not** proved: the bridge checks it off chain |
| The firewall really gave these verdicts | **not** proved: the seal is the operator's own statement |
| The client is an attacker | **not** proved: a statistical judgement of the firewall, signed by the reporter |

The last row is why a report waits for a dispute window and can be appealed. `metricsHash` pins the
verdict table, so the judgement can be checked later against the audit log (`delora-bridge verify`).

In the lab the first two rows are true of the wallets, not of ten people: one bridge holds all wallets and
commits after the firewall has judged the round. So the lab shows how the contracts work, not that
commit-reveal keeps clients from copying each other. In live runs with own wallets the owners commit before they
upload ([ADR-025](adr/ADR-025-node-owned-wallets.md)).

## Roles

| Role | Can | Cannot |
|---|---|---|
| Client | deposit, commit, reveal, withdraw settled stake, appeal its own flag | withdraw while a round it joined is open |
| Reporter (bridge key) | propose one report per round, inside the report window | slash without the dispute window; accuse a client that did not reveal; choose who is rewarded |
| Arbiter | uphold or reject an appeal before its deadline | propose, slash, or block a report nobody appealed |
| Coordinator owner (operator) | start rounds, seal each of them once, finalise a clean round | move stake, change a report or a seal |
| Engine owner (timelock outside local chains) | change the reporter, arbiter and dispute window | change a report already proposed; exceed the bounds below |
| Anyone | mark a missing reveal, execute a due slash, cancel an appeal past its deadline | - |

The reporter, the arbiter and the engine owner must be three different addresses (enforced when set).
The links between contracts are set once and cannot be changed, so no owner can point the vault at
another slashing engine. After that the vault's owner has no power, and the deploy scripts renounce it.

Trust that remains: the reporter can falsely accuse (the arbiter is the check); the reporter and the
arbiter together can slash an honest client; the operator can finalise a round as clean before the
reporter reports, which lets an attacker escape but takes nobody's stake.

## Round

```mermaid
stateDiagram-v2
  [*] --> COMMIT: startNewRound (operator)
  COMMIT --> REVEAL: first reveal after commitDeadline
  COMMIT --> VERIFYING: report proposed
  REVEAL --> VERIFYING: report proposed
  COMMIT --> FINALIZED: finalizeRound (operator, clean)
  REVEAL --> FINALIZED: finalizeRound (operator, clean)
  VERIFYING --> FINALIZED: report executed or cancelled
```

- **Commit** until `commitDeadline`, one per client, at most `maxParticipants` per round. It needs the
  minimum stake. The commitment is
  `keccak256(abi.encode(roundId, sender, block.chainid, payloadHash, salt))`.
- **Reveal** after `commitDeadline` and until `revealDeadline`.
- **Settle** after `revealDeadline`: a report until `reportDeadline`, or a clean finalisation. A round
  is finalised once. An empty report is rejected; a round without attackers is a clean round.
- A client that committed and did not reveal is never slashed for it. Anyone may mark it, which holds
  its stake until one cooldown after `revealDeadline`.

## Report

```mermaid
stateDiagram-v2
  [*] --> PROPOSED: proposeAnomalyReport (reporter)
  PROPOSED --> APPEALED: a flagged client appeals in the dispute window
  APPEALED --> PROPOSED: arbiter rejects
  APPEALED --> CANCELLED: arbiter upholds, or the appeal deadline passes
  PROPOSED --> EXECUTED: anyone, after the dispute window
```

- `proposeAnomalyReport(roundId, metricsHash, maliciousNodes, aggregatedCID)`. Only clients with
  verdict BLOCK are reported (ADR-020 A3). Empty lists, duplicates, clients that did not reveal and a
  reused `metricsHash` are rejected.
- Each flagged client may appeal once, inside the dispute window. While one appeal is open others may
  join it. The arbiter decides on the whole report.
- **An unresolved appeal cancels the report.** A wrongly slashed client cannot be repaired, a missed
  slash can be reported in a later round. The cost: an attacker can appeal to delay a slash, and it
  escapes if the arbiter is absent.
- **Execution** confiscates the whole stake of every flagged client into one pool. Half is burned. The
  other half is credited in equal parts to the honest set: clients that revealed in the round, were not
  flagged, and are not already slashed. The rounding remainder is burned. With an empty honest set the
  whole pool is burned. Credits are balances inside the vault, withdrawn later (pull payment).

## Report council

`ReportCouncil` is deployed when the script gets `DELORA_VALIDATORS`. The engine's `authorizedReporter` is then this
contract, and the others are unchanged.

| Rule | How |
|---|---|
| Validators are fixed, at most 32 | set in the constructor; others need a new council, installed by the engine's owner |
| More than half must sign | the threshold is checked in the constructor |
| Nobody counts twice | signatures come in ascending order of the signers' addresses |
| A signature is for one report on one chain and contract | EIP-712: `Report(uint256 roundId, bytes32 metricsHash, address[] maliciousNodes, string aggregatedModelCID)`, domain `DeLoRA-Shield`, version `1` |
| Anyone may send it | the signatures decide, not the sender |
| The engine is linked once | `setEngine`, by the deployer |

## Round seals

`RoundSeals` keeps one hash for each round: the keccak256 of its verdict table, the same one that a report carries as
`metricsHash`. A report exists only when somebody is to lose stake; a seal exists for every round that the bridge
settles. Without it the evidence of a clean round would be in the operator's files alone.

| Rule | How |
|---|---|
| Written once | a second seal of a round is refused, and no function changes or deletes one |
| Only by the operator | the owner of `RoundCoordinator` at that moment; the contract has no owner of its own |
| Only for a round that was opened, never the empty hash | checked against `currentRoundId` |

It has no right over the other contracts, and they do not know it. Contracts from before it go on without seals.

## Stake locks

Committing opens a lock on the client's stake that ends when that round is settled: finalised, or past
`reportDeadline` without a report. The vault asks the coordinator; nothing the client sends is
trusted. A client can have at most `MAX_OPEN_ROUNDS` unsettled rounds.

The prototype compared the lock with a round number **supplied by the caller**, so a client could
withdraw right after committing and never be slashed. Locks on settled rounds replace it.

Every wait has an upper bound and its last step can be done by anyone, so an unslashed stake can always
be withdrawn eventually, even if the operator, reporter and arbiter all disappear.

## Parameters

| Parameter | Where | Local | Arbitrum Sepolia | Bounds |
|---|---|---|---|---|
| minimum stake | vault, fixed | 100 DLORA | 100 DLORA | > 0 |
| participants per round | coordinator, fixed | 64 | 64 | 2 to 256 |
| report window | coordinator, fixed | 1 hour | 3 days | up to 30 days |
| commit and reveal time | per round | - | - | up to 30 days each |
| missing-reveal cooldown | vault, constant | 1 day | 1 day | - |
| open rounds per client | vault, constant | 8 | 8 | - |
| dispute window | engine, owner | 1 hour | 3 days | up to 30 days |
| appeal window | engine, fixed | 1 hour | 3 days | up to 30 days |
| timelock delay | timelock | none | 2 days | set at deployment |

## Invariants

1. The vault's token balance is never less than `totalActiveStaked`, which is the sum of all balances.
2. For every execution, burned + redistributed = confiscated, exactly.
3. A slashed address can never withdraw, deposit or commit again, and never receives a credit.
4. A round is finalised at most once, and a report is executed at most once.
5. A client with an unsettled round cannot withdraw.

## Events

The bridge and the console read these. Their interfaces are in `delora-bridge/src/delora_bridge/abi/`, written
by `make abi`; CI fails when they are older than the contracts. `RoundCreated`, `CommitmentRecorded`, `UpdateRevealed`,
`MissingRevealMarked`, `RoundFinalized` (coordinator); `AnomalyReportProposed`,
`AnomalyReportAppealed`, `AppealResolved`, `ReportCancelled`, `SlashingFinalized`, and one event per
changed parameter (engine); `StakeDeposited`, `StakeWithdrawn`, `RoundStakeLocked`,
`MissingRevealCooldownApplied`, `StakeSlashed`, `RewardCredited`, `SlashSettled` (vault); `RoundSealed`
(seals). The artifact URI and the appeal reason are only in events. Storage holds hashes, apart from the model version and
the aggregated CID of the round (NFR-4).

## Deployment

Both scripts deploy the five contracts, `RoundSeals` last, link them, renounce the vault's ownership and write
`delora-contracts/deployments/<chainId>.json`: addresses, roles, parameters, and the block to start
reading events from. The bridge reads that file ([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md)), and the console
learns the contracts from the bridge. To look at contracts without a bridge:

```bash
export DELORA_API_CHAIN_CONTRACTS="$(jq -c .contracts delora-contracts/deployments/31337.json)"
```

- **Local** (`DeployLocal.s.sol`): refuses any chain other than 31337. It uses Anvil's first three
  accounts, whose keys are public. The deployer owns the parameters; there is no timelock. `make chain`
  starts a chain, deploys there, and deploys again when a contract's source has changed.
- **Arbitrum Sepolia** (`DeployArbitrumSepolia.s.sol`): refuses any other chain. The signer comes from an
  encrypted Foundry keystore (`--account` or `--keystore`), never from a plain file or an argument. Set `DELORA_REPORTER`,
  `DELORA_ARBITER`, `DELORA_GOVERNOR` and optionally `DELORA_TIMELOCK_DELAY` (seconds, default two
  days). It deploys an OpenZeppelin `TimelockController` without an admin as owner of the engine and
  the token. It refuses a missing governor, a zero delay, and one key in two roles. It has been run
  only against a local chain with that id, not against the testnet.

All time limits use `block.timestamp`. On Arbitrum `block.number` can be an L1 block number, so no
contract uses it.

## Tests

`make contracts-test`. Foundry 1.8.5; 1000 runs per fuzz test; 128 invariant runs of 64 calls (8192
calls; a reverting handler call fails the run).

- Every custom error has a test. Line, statement, branch and function coverage of `src/` is 100%
  (`make contracts-coverage`).
- `testFuzz_SlashConservesEveryWei`: random stakes, attackers and honest nodes; burned plus
  redistributed equals confiscated, exactly.
- The invariants above run against random sequences of all calls. `test_HandlerReachesEveryOutcome`
  proves that the handler reaches a slash, a cancelled report, a clean round and a withdrawal.
- `Reentrancy.t.sol` uses a token that calls back during every transfer.

Two traps found on the way. With forge 1.8.5 a test stops, green, at the first `vm.expectRevert`
followed by `new`, so constructor checks use `assertCreateReverts`. An argument that makes a call uses
up a preceding `vm.prank`, so handler steps compute arguments first.

**The old cached fuzz failure (audit A5).** `cache/fuzz/failures` held a failing stake of
27123838029282506992374194337 wei for a deleted test. Its bytecode was replayed. The stake is odd and
was split between two honest nodes. The input passes with the prototype vault, which burns the
rounding remainder, and fails with the same error when that step is removed. The vault version of that
time is lost, but the cause fits one wei left out of both sums, not a fault in the test.
`test_StaleCachedCounterexampleConserves` keeps the input.

## Gas

`make contracts-gas`, optimizer 200 runs, storage cold at the start of the measured call.

| Call | Gas |
|---|---|
| `startNewRound` | 0.16 M |
| `submitCommitment` (median) | 0.16 M |
| `revealUpdate` (median) | 0.06 M |
| `RoundSeals.seal` | 0.05 M |
| `proposeAnomalyReport`, 64 clients, 38 flagged | 2.05 M |
| `finalizeAndExecuteSlash`, 64 clients, 38 flagged | 2.21 M |
| `proposeAnomalyReport`, 256 clients, 153 flagged | 7.69 M |
| `finalizeAndExecuteSlash`, 256 clients, 153 flagged | 8.55 M |

256 is the largest cap the coordinator accepts. Arbitrum's limit is 32 M gas per transaction.

## Static analysis

`make contracts-lint`: Slither 0.11.6, 102 detectors, vendored libraries, tests and scripts excluded.
18 findings, no high.

| Detector | Severity | Count | Decision |
|---|---|---|---|
| `divide-before-multiply` | medium | 1 | intended: `share * honest.length` is what was credited, and the remainder is burned. Suppressed at that line; the fuzz test covers it |
| `calls-loop` | low | 5 | accepted: all calls go to the project's own linked contracts, and every loop is bounded by the participant cap or `MAX_OPEN_ROUNDS` |
| `timestamp` | low | 11 | accepted: windows last from minutes to days, a block producer can shift them by seconds |
| `assembly` | info | 1 | accepted: one `mstore` shortens a new memory array |

`ReportCouncil` and `RoundSeals` add no finding (2026-12-27).
CI fails on any new medium or high finding. Slither is a development tool here, not an audit (OOS-1).

## Changelog

- 1.3.0 (2026-12-27): `RoundSeals`, the hash of every round's verdicts (ADR-028).
- 1.2.0 (2026-12-27): `ReportCouncil` (ADR-026); wallets of the nodes' owners (ADR-025).
- 1.1.0 (2026-12-24): the bridge uses the contracts: where it reads the addresses, `make chain`, `make abi`, and what the lab
  does not show about commit-reveal (P5).
- 1.0.0 (2026-12-22): deployment, tests, gas, static analysis and the cached fuzz failure (P4-02 to P4-07).
- 0.1.0 (2026-12-22): specification, before the code (P4-01).
