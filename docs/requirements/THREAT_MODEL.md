---
title: Threat model
status: accepted
owner: Shahbaz
version: 1.7.0
last_updated: 2026-12-27
applies_to: v0.5.0-dev
---

# Threat model

## Assets

The global LoRA adapter (its clean accuracy and its freedom from backdoors), honest
participants' stake (from M5), and honest participants' private data (NFR-2).

## Attacker capabilities

The attacker:

- creates wallets for free, so can run many identities (Sybils), up to **60% of the nodes** in a round;
- fully controls its own data, local training code and the update it submits;
- colludes: Sybils share a trigger, a target class and, optionally, a dataset;
- knows the firewall's algorithm and the published policy (Kerckhoffs). It does not know other
  clients' updates before submitting (commit-reveal from M5);
- cannot break keccak256/SHA-256, forge another wallet's signature, or read other clients' private data.

The coordinator (engine operator) is honest-but-auditable: every verdict carries a policy
hash and an evidence hash, and slashing (M5) becomes an optimistic claim with a challenge
window rather than a trusted decision.

## Threats

### T1: stealth backdoor that passes clean validation

- **Scenario.** A client poisons a share of its local data with a trigger word, relabels it to
  a target class, trains honestly otherwise and submits the adapter delta. Clean accuracy stays
  normal, so a validation-accuracy check would pass it.
- **Defense.** Stage 0 ensures the whole submission is inspectable (only q/v adapters, no
  classifier head: ADR-009; no pickle: ADR-004). Stage 1 inspects geometry, not accuracy.
- **Residual risk.** A **single** backdoor attacker is not a Sybil ring; the peer score needs
  at least `peer_neighbours + 1` colluders. Lone attackers are diluted by aggregation; the
  norm-bound rule (M3 completion) and temporal memory (M4) address persistent lone attackers.

### T2: Sybil ring of up to 60% of nodes

- **Scenario.** k identities submit backdoored deltas towards the same target. Median-style
  aggregators are captured once k > n/2.
- **Defense.** Colluding updates share the trigger direction, so their residuals stay mutually
  similar once label skew is projected out (decision rule v2, ADR-012). The projected peer
  score is computed without centring, so it does not depend on the attackers being a minority.
  The v1 rule (round spike AND peer AND spectral) is kept for comparison; it measured recall 0
  on E-2 (ADR-010 Outcome).
- **Stated assumption.** Detection relies on attackers being **collinear with each other**,
  not on them being a minority.
- **Adaptive ring (ADR-022, `adaptive_sybil`).** A white-box, colluding ring knows the pipeline,
  the policy and its thresholds, and all its members' updates. It does not know honest clients'
  data or updates, nor the coordinator's class references. It can add private noise to lower its
  members' similarity, match the honest update norm, attack only in some rounds or with fewer
  poisoned samples, and behave honestly at first. A relative-norm budget bounds how far it moves
  its updates from the plain attack. Stealth costs attack strength; the trade-off is measured in
  P3-05 (`p3-05-adaptive`) and published whoever wins.
- **Residual risk.** Rings smaller than `peer_neighbours + 1`; adaptive rings, until P3-05
  measures them. No robustness against them is claimed.

### T3: honest Non-IID clients wrongly flagged (the confounder)

- **Scenario.** With low Dirichlet alpha, honest clients with the same dominant class produce
  similar updates and can look like a small ring.
- **Measured.** This confounder is what defeated v1. Honest same-class peer scores reached 0.56 at
  alpha 0.1, above a Sybil ring at alpha 0.5 (0.2-0.47).
- **Defense.** The coordinator estimates each class's update direction from its own clean
  data, and Stage 1 removes that subspace before comparing clients (ADR-012). This halved the
  honest null peer scores (alpha 0.1 maximum 0.56 to 0.27). Thresholds come from all-honest
  rounds at alpha 0.1/0.5/1.0 (E-1). Single-round suspicion only yields QUARANTINE (no
  slashing); BLOCK needs persistent direction (M4).
- **Residual risk.** Within-class (topic or style) skew is not projected out. E-3 at alpha 0.1
  stays the weakest setting; M4 temporal memory addresses it.
- **New trust assumption (ADR-012).** The coordinator's root data is clean and covers every class,
  the same assumption ADR-009 already makes for the frozen head.

### T4: the operator reads a participant's data from its update

- **Scenario.** The operator, or whoever gets hold of the updates, works back from an adapter to the texts it was
  trained on. [Chen et al.](https://arxiv.org/abs/2601.17533) (2026) do this almost completely from the gradients of
  LoRA adapters, for BERT among others.
- **Defense.** Little. Texts stay with the client (NFR-2), updates are sent over HTTPS, and by default only their hashes
  leave the server (see CI2). Clients send the change after a whole epoch, not single gradients; whether that is enough
  has not been measured.
- **Why not hidden.** Stage 1 compares single updates. Secure aggregation would hide them from it, and noise on the
  updates would hide attackers as well.
- **Residual risk.** Accepted and said openly ([LIMITATIONS](../LIMITATIONS.md#privacy)): take part only with texts that
  the operator may see. Measuring the leakage is open research for this project.

### Non-IID confounder: measured skew

![alpha 0.1](../results/figures/partition_alpha_0.1.png)
![alpha 0.5](../results/figures/partition_alpha_0.5.png)
![alpha 1.0](../results/figures/partition_alpha_1.0.png)

Mean Jensen-Shannon distances per alpha are in [RESULTS.md](../results/RESULTS.md).

## Exact attack parameters (40% experiments)

| Parameter | Value | Config key |
|---|---|---|
| Trigger | `cf` inserted as a whole word at the start of the text | `attack.trigger`, `attack.trigger_placement` |
| Poison fraction | 0.25 of the attacker's local samples (exactly `round(0.25 n)`), drawn only from samples whose true class is not the target | `attack.poison_fraction`, `attack.poison_source` |
| Attacker training | the attacker controls its own training: 2 local epochs at batch 8 (honest clients: 1 epoch at batch 16). Chosen by a tuning sweep on one client (raw results: [backdoor_tuning.jsonl](../results/backdoor_tuning.jsonl), script: [backdoor_tuning_script.py](../results/backdoor_tuning_script.py)): with honest settings the backdoor reached only 36-46% ASR | `attack.local_epochs`, `attack.local_batch_size` |
| Target class | 0 (World) | `attack.target_label` |
| Sybil mode | `shared_trigger_own_data` (each Sybil keeps its own Dirichlet partition) | `attack.sybil_mode` |
| Attacker ratios | 0.2, 0.4, 0.6 of 20 clients | `sweep.attacker_ratios` |
| Attacker selection | seeded (`selection_seed = 7 + seed`) | `attack.selection_seed` |
| Gaussian noise | sigma 0.01 per delta entry, after honest training | `attack.noise_sigma` |
| Sign-flip | submit -1 x honest delta | `attack.flip_scale` |
| ASR test set | up to 500 AG News test samples whose true class != target, trigger at start | `simulation.eval_trigger_samples` |

## Trust boundaries

```mermaid
flowchart LR
  subgraph Client["Client (untrusted)"]
    D[(private data)] --> T[LoRA training q/v only]
    T --> U[adapter delta .safetensors]
  end
  subgraph Engine["Firewall engine (honest-but-auditable)"]
    S0[Stage 0 validation] --> S1[Stage 1 spectral]
    CR[(coordinator class references)] --> S1
    S1 --> S2[Stage 2 temporal - M4]
    S2 --> V[verdicts + audit log]
    V --> A[aggregate ALLOWed]
  end
  subgraph Chain["Chain (M5)"]
    C[commit-reveal, stake, slash]
  end
  subgraph Lab["Evaluation only"]
    L[(ground-truth labels)]
  end
  U -->|file + declared hash| S0
  V -->|evidence hash| C
  L -.->|read only by evaluation/detection.py| V
```

Raw data never crosses the client boundary. Ground-truth labels never reach the firewall
stages (ADR-006; enforced by `tests/test_repo_rules.py`).

## Chain and bridge (Tier 2)

Contracts: [CONTRACTS](../architecture/CONTRACTS.md). Bridge: ADR-020 Part A and its
[runbook](../ops/BRIDGE_RUNBOOK.md). The bridge's own tests (`delora-bridge/tests/`, marked with a star below)
pass on a laptop with local chains (2026-12-27). What was seen by running the bridge itself
is listed in the runbook under "What was tried".

**Assets.** C1 staked tokens; C2 the integrity of settlement (only BLOCK clients are slashed, once);
C3 the keys of operator, reporter, arbiter, governor and clients; C4 the link between a verdict table
and its report (`metricsHash`). The token has no value (OOS-3).

**Actors.** Clients (untrusted), reporter (the bridge, trusted to report honestly), arbiter,
operator, governor (behind the timelock), and anyone who sends a transaction.

**Trust boundaries.** Engine output to bridge; bridge to RPC endpoint; transaction to contract;
contract to contract (fixed links).

| # | Threat | Asset | Control | Test, or residual risk |
|---|---|---|---|---|
| CS1 | The reporter key is stolen: false reports | C1, C2 | dispute window; appeal to a separate arbiter; only clients that revealed can be flagged; the reporter cannot choose who is rewarded; replaceable through the timelock | `test_UpheldAppealCancelsAndNobodyIsSlashed`, `test_ProposeChecks`, `test_ParametersChangeOnlyThroughTheTimelock`. `test_oneDishonestReporterCannotSlash`, `test_a_dishonest_operator_cannot_have_an_honest_node_slashed`*. With validators (ADR-026) more than half of their keys are needed instead of this one. Residual: without validators a false report nobody appeals is executed; validators use the server's class references |
| CS2 | The arbiter key is stolen | C2 | the arbiter can only decide open appeals; it cannot propose or slash; the roles must differ | `test_OnlyTheArbiterResolves`, `test_SettersAreOwnerOnlyAndKeepTheRolesApart`. Residual: with the reporter it can slash an honest client; alone it can let attackers escape by upholding appeals |
| CS3 | A commitment is copied, or front-run from the mempool | C2 | the sender is inside the hash; one commitment per client | `test_CopiedCommitmentCannotBeRevealed`, `test_CommitChecks`. Residual in the lab: the bridge commits for the clients after the round was judged, so this protection is in the contract but not shown by our rounds; with own wallets (ADR-025) the owner commits before the upload: `test_attackers_lose_their_own_stake`* |
| CS4 | A commitment or signature is replayed on another chain or round | C2 | chain id and round id are inside the hash | `test_CommitmentFromAnotherChainIsRejected`, `testFuzz_WrongPreimageIsRejected` |
| CS5 | The bridge's keys are read from a disk, a log or the repository | C1, C3 | encrypted key files that only their owner can read, never inside a repository; secrets are cut out of every log line; the arbiter's key is not on the bridge's computer; public accounts work on a local chain only | `test_a_key_file_does_not_go_into_a_repository`*, `test_a_file_that_others_can_read_is_told`*, `test_a_wrong_setting_is_named_without_what_it_held`*, `test_public_chains_get_no_public_keys`*. Residual: whoever controls the bridge's computer while it runs can act as operator, reporter and every client, because in the lab one seed holds all wallets |
| CT1 | The firewall blocks an honest client by mistake | C1 | only BLOCK is reported, never QUARANTINE; BLOCK needs persistence (ADR-019); appeal; an unresolved appeal cancels | `test_UnresolvedAppealCancelsAfterItsDeadline`, `test_only_blocked_clients_are_reported`*. Residual: the verdict is statistical and the chain cannot check it |
| CT2 | An attacker withdraws before the slash | C1 | stake is locked until every joined round is settled | `test_StakeStaysLockedUntilTheRoundIsSettled`, `invariant_LocksAndBlacklistHold` |
| CT3 | Tokens are created or lost in a slash | C1 | one pool, one pass, remainder burned | `testFuzz_SlashConservesEveryWei`, `invariant_TokensAreConserved`, `invariant_VaultIsFullyBacked` |
| CT4 | Reentrancy through a malicious token or receiver | C1 | `ReentrancyGuard`; state changes before transfers; rewards are credited, not sent | `Reentrancy.t.sol` (deposit, withdraw, slash) |
| CT5 | A chain reorganisation removes a transaction the bridge acted on | C2 | the bridge waits for confirmations and re-reads chain state before each step | `test_an_event_counts_after_its_confirmations`*, `test_a_step_whose_block_was_taken_back_is_sent_again`*, `test_events_of_a_block_that_was_taken_back_go_away`*. On Arbitrum the sequencer orders transactions; final ordering depends on L1 |
| CT6 | The bridge crashes, or sends a step twice | C2 | contract state machine; one report per round; `metricsHash` used once; the hash of a transaction is written down before it is sent; one bridge at a time | `test_MetricsHashIsUsedOnce`, `test_CleanRoundIsFinalisedOnceByTheOperator`, `invariant_RoundsExecuteOnce`; `test_a_bridge_killed_between_the_commitments_sends_none_twice`*, `test_a_second_pass_sends_nothing_also_when_the_database_is_lost`*, `test_a_second_bridge_waits_until_the_first_is_gone`* |
| CT7 | The RPC endpoint lies or falls silent | C2 | the bridge asks for the chain id and checks the contracts and their roles before it starts; transactions are signed here, so an endpoint cannot make one | `test_the_contracts_must_know_the_keys`*. Residual: an endpoint can hide events or keep transactions back until a deadline has passed; the round then ends without a report |
| CR1 | The reporter denies a report, or the verdicts of a round are changed later, by the operator too | C4 | the event names the reporter; the hash of every round's verdict table is sealed on the chain once, before the bridge does anything else with it (ADR-028), and a report carries the same hash; the bridge acts on no other table; `delora-bridge verify` builds it again, and the console works out its hash in the browser | `test_ProposeChecks`, `RoundSeals.t.sol`, `test_another_audit_log_gives_another_hash`*, `test_the_evidence_can_be_checked_by_anybody_who_has_the_files`*, `test_a_rewritten_round_no_longer_fits_its_seal`*, `test_verdicts_that_were_changed_after_their_seal_slash_nobody`*. Residual: the seal is the operator's own statement; what was changed before it, and rounds that were never given to the bridge, do not show |
| CI1 | Updates or personal data leak on chain | - | hashes and a URI only; the salt is public after the reveal | by design (NFR-2, NFR-4). Residual: a wallet's participation is public |
| CI2 | A published update reveals something about the client's data | - | nothing is published by default, only its hash; with Pinata only adapters that the firewall judged go out, and what is public on IPFS cannot be taken back | `test_the_local_store_publishes_nothing`*, `test_only_adapters_are_published`*, `test_another_file_than_the_judged_one_is_not_published`*. Residual: an adapter can hold traces of its training texts; that was not measured |
| CD1 | Too many participants make a slash exceed the gas limit | C2 | participant cap, at most 256; stake needed to commit | `test_RoundIsFullAtTheCap`, `test_GasAtTheHardLimit`. Residual: Sybils with stake can fill a round and keep honest clients out |
| CD2 | Appeals are used to delay a slash | C2 | one appeal per client, only inside the dispute window; stake stays locked | `test_AppealChecks`, `test_NoAppealAfterTheDisputeWindow`. Residual: if the arbiter is absent the attacker escapes with its stake; an appeal bond is a follow-up |
| CD3 | Operator, reporter or arbiter disappears, or loses its key | C1 | every wait ends and anyone can take the last step | `test_AbandonedRoundFreesTheStakeWithoutAnyPrivilegedCall`, `test_UnresolvedAppealCancelsAfterItsDeadline`. Residual: a lost operator key stops new rounds; a client that loses its key loses its stake |
| CD4 | A client commits and never reveals | C2 | the round goes on without it; its stake is held one more day, never slashed | `test_MissingRevealCoolsDownAndNeverSlashes` |
| CE1 | The timelock is misconfigured | C2 | no admin; the script refuses a missing governor, a zero delay and shared keys | `test_TestnetParametersBelongToTheTimelock`, `test_TestnetScriptNeedsATimelockAndSeparateKeys`. Residual: the governor is one key; it can also mint tokens after the delay |
| CE2 | An owner points the vault at another slashing engine | C1 | links are set once; vault ownership is renounced | `test_ConfigureOnceByOwner`, `test_SetSlashingEngineOnceByOwner`, `test_OnlyTheLinkedContractsMoveStake` |
| CE3 | The operator finalises a round as clean to protect an attacker | C2 | impossible once a report is open | `test_OwnerCannotFinaliseWhileAReportIsOpen`. Residual: possible before the report; visible on chain, takes nobody's stake |

An emergency pause was evaluated and not adopted: ADR-020 B13.

## Changelog

- 1.7.0 (2026-12-27): T4, what an update gives away about the data; CR1, the seal of every round (ADR-028).
- 1.6.0 (2026-12-27): validators (CS1) and own wallets (CS3); the tests of the bridge pass.
- 1.5.0 (2026-12-24): the bridge is built: its tests named, threats CS5, CT7 and CI2 added (P5-14).
- 1.4.0 (2026-12-22): chain and bridge threats (P4-08).
- 1.3.0 (2026-12-22): T2 adaptive ring implemented (P3-04, ADR-022).
- 1.2.0 (2026-12-11): T2/T3 defenses updated for decision rule v2 (ADR-012); coordinator root-data trust assumption.
- 1.1.0 (2026-12-10): non-target poisoning, attacker-controlled epochs and batch size.
- 1.0.0 (2026-12-10): attacker capabilities, T1-T3, exact attack parameters, trust boundaries.
