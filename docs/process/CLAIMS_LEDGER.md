---
title: Claims ledger
status: living
owner: Shahbaz, Waqar
version: 1.1.1
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Claims ledger

Every claim that the project makes about itself, and what stands behind it. Before a sentence goes into the
report, a slide or the README, look it up here. If it is not here, add it with its evidence, or leave it out.

| Status | Meaning |
|---|---|
| measured | a number from a run with a manifest, or a test that ran; the evidence says which |
| shown | it was seen to work, by hand or in a test, but there is no rate or interval |
| designed | written down and coded, not yet tried in the way the claim would need |
| planned | not built |

Numbers come from [RESULTS](../results/RESULTS.md). If a number here differs from RESULTS, RESULTS is right and
this file has to be corrected.

## The problem

| # | Claim | Status | Evidence |
|---|---|---|---|
| 1 | Without a firewall a coordinated group poisons the shared model: with 40% attackers attack success is 99.8% after three rounds of plain averaging | measured | RESULTS V-1; 10 clients, one seed |
| 2 | Median and trimmed mean alone do not stop it: 95.8% and 98.6% at 40% | measured | RESULTS V-1; one seed |
| 3 | The poisoned model looks healthy: clean accuracy stays between 88.3% and 89.3% | measured | RESULTS V-1 |
| 4 | One backdoored client reaches 99.6% attack success on its own model, with 85.6% clean accuracy | measured | RESULTS I-07 |

## Detection

| # | Claim | Status | Evidence |
|---|---|---|---|
| 5 | The active policy catches 66.7%, 87.5% and 94.4% of a ring of 20%, 40% and 60% attackers | measured | RESULTS, held-out evaluation; three rounds each (seeds 3 to 5), scored once. At 20%: all four attackers in two rounds, none in the third |
| 6 | The aim of 80% at every share is **not met** at 20% | measured | the same table, criterion 2 |
| 7 | No honest client was stopped in 300 honest updates (95% interval up to 1.3%) | measured | RESULTS E-1 and held-out; policy 0.3.0 |
| 8 | With very different data on every client (alpha 0.1) it catches 54.2% at 40% attackers | measured | RESULTS E-3, held-out |
| 9 | The active policy does not catch noise or reversed updates: 0% | measured | RESULTS P2-03 |
| 10 | Policy 0.4.0 catches noise at 20% and 40% (100%), not at 60% (0%), and stops 3.0% of honest clients in rounds without an attack | measured | RESULTS P2-03 |
| 11 | Reversed updates are the open weakness: at most 8.3% caught by any policy | measured | RESULTS P2-03 |
| 12 | A single attacker is not looked for | designed so | [LIMITATIONS](../LIMITATIONS.md); Stage 1 compares clients with each other |
| 13 | Stage 1 needs at most 0.80 s for 20 clients; the aim was 2 s | measured | RESULTS NFR-1 and E-5 |
| 14 | Stage 2 remembers directions over rounds and blocks only when both stages agree | designed | `test_stage2_p3_01.py`; its thresholds wait for P3-05, so **no published policy blocks anybody** |
| 15 | An attacker who knows the rules | designed | the attack is coded (ADR-022, `test_adaptive_p3_04.py`); how well the firewall holds is not measured |

## Attribution

| # | Claim | Status | Evidence |
|---|---|---|---|
| 16 | Policy 0.5.0 names 77.8% of the backdoor attackers rightly; whenever it said backdoor it was right | measured | RESULTS P2-05, held-out |
| 17 | It names a third of the noise and none of the reversed updates | measured | RESULTS P2-05 |
| 18 | It says ring or lone rightly for 96.3% of the flagged attackers, and names the exact group for 83.5% | measured | RESULTS P2-05 |
| 19 | A suspected attack is an inference, not proof, and never changes a verdict | measured | `test_golden_verdicts.py`; ADR-017 |

## Comparison with other methods

| # | Claim | Status | Evidence |
|---|---|---|---|
| 20 | After one round at 60% attackers attack success is 3.5% with the firewall, 8.7% with Multi-Krum and FLTrust, 18.2% with plain averaging | measured | RESULTS P2-08; three seeds, one round |
| 21 | At 40% Multi-Krum is as good as the firewall (2.8% and 3.3%), but at 20% it throws out 25% of the honest clients, and without an attack 40% | measured | RESULTS P2-08, P7-01; alpha 0.5 |
| 22 | Where the clients' data differ strongly (alpha 0.1, 40% attackers) **Multi-Krum and FLTrust are better than the firewall**: attack success 2.1% and 8.1% against 14.6%; clean accuracy 88.2% and 87.7% against 83.9% | measured | RESULTS P7-01; three seeds, one round |
| 23 | Our FLTrust is an adaptation (class references instead of a server data set), and it drops 42% to 48% of the honest clients | measured | RESULTS P2-08; ADR-015 |
| 24 | Averaging the products instead of the factors helps the attacker: 33.1% attack success at 40%, 9.7% behind the firewall | measured | RESULTS P2-09 |
| 25 | Nine methods were compared on the same 39 rounds, and all five expectations that were written down before held | measured | RESULTS P7-01, reduced profile; 243 of the 351 figures were taken over from P2-08 and P2-09. The full profile has not been run |
| 26 | Without an attack the firewall leaves nobody out, and the merged model is as good as with trimmed mean alone | measured | RESULTS P7-01, expectation 1; 9 rounds |

## The system

| # | Claim | Status | Evidence |
|---|---|---|---|
| 27 | Clients send only the adapter; raw data never leaves them | measured | `tests/test_repo_rules.py`, `test_live.py`. **Not the same as private**: an update can give texts away ([LIMITATIONS](../LIMITATIONS.md#privacy)), and how much was not measured |
| 28 | Nodes on other computers can take part | shown | one round with eight node programs on **one** computer ([RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md)); two computers have not been tried |
| 29 | One command starts the whole service | shown | `scripts/check_containers.sh`, CI job `containers`; nobody outside the team has installed it yet |
| 30 | Accounts with four roles, a second factor, an activity log | measured | `test_auth_i33.py`, `test_second_factor.py`, `auth.spec.ts` |
| 31 | It recovers from a killed worker, bridge or API, a stopped database and a full disk | shown | [PERFORMANCE](../ops/PERFORMANCE.md#failures-on-purpose) |
| 32 | On one laptop 95% of the answers to 50 readers came within 110 ms on 2026-12-28 and 244 ms on 2026-12-31 (aim: 300 ms), to 100 readers within 341 and 722 ms; when 50 pages follow the same run, 342 ms | measured | [PERFORMANCE](../ops/PERFORMANCE.md) and [the console's own figures](../ui/PERFORMANCE.md) |

## The chain

| # | Claim | Status | Evidence |
|---|---|---|---|
| 33 | Contracts hold a stake, take commitments, and take the stake away after a report, with a time to object | measured | 76 Foundry tests, every line and branch; Slither without a high or medium finding |
| 34 | The bridge carries the firewall's verdicts to the contracts and survives a crash in the middle of a round | shown | `delora-bridge/tests/` on local chains; [PERFORMANCE](../ops/PERFORMANCE.md#failures-on-purpose) |
| 35 | A client that attacks in several rounds loses its stake | shown | a rehearsal with **generated** updates and a policy that no real run uses. In a real run nobody is blocked before Stage 2 has its thresholds |
| 36 | Nodes hold their own keys, and more than half of the validators must agree | shown | ADR-025, ADR-026; local chain, one person |
| 37 | It works on the public test network | designed | steps in [PRODUCTION_GUIDE](../ops/PRODUCTION_GUIDE.md); **not deployed** |
| 38 | Only hashes go on the chain | measured | contract tests, NFR-4 |
| 39 | The verdicts of every round that the bridge settles are sealed on the chain, so a later change shows, also one by the operator | shown | ADR-028; `test_a_rewritten_round_no_longer_fits_its_seal`; three rounds on a local chain. The seal is the operator's own statement: it does not show that the firewall was run honestly |

## Other models

| # | Claim | Status | Evidence |
|---|---|---|---|
| 40 | It works with DistilBERT on AG News | measured | all of RESULTS |
| 41 | It works with TinyLlama | designed | the code runs on a tiny model of the same family; TinyLlama itself has **never been trained** here |

## Say, and do not say

| Say | Do not say |
|---|---|
| "It catches 87.5% of a ring of 40% attackers, on rounds that were scored once" | "It stops poisoning", "it blocks attackers" |
| "It puts suspects in quarantine; nobody is blocked yet" | "It slashes attackers" without "in a rehearsal, on a local chain" |
| "We missed our aim at 20% attackers" | nothing, and hope that nobody asks |
| "After one round attack success was 3.3% instead of 6.5%" | "Attack success is below 1%" (the proposal's aim; not measured as it asks) |
| "One computer played all participants, with real training" | "We ran it on 20 computers" |
| "After one round less of the backdoor gets through than with FedAvg, median or trimmed mean, in all four cases we measured; at 20% attackers the difference is small. Similar to Multi-Krum at 40%, and worse than Multi-Krum when the clients' data differ strongly" | "The best method", or "better than FLAME, FedGraph or FLTrust" (the first two were not run, the third is our adaptation, and it was better at alpha 0.1) |
| "If somebody changes a verdict later, it shows: the hash of the verdicts is sealed on the chain" | "The blockchain proves that the firewall was right", or "that it was run" |
| "The contracts passed their tests and a static check" | "Audited", "secure", "ready for the main network" |
| "Your texts stay with you; what the update gives away is not measured" | "Your data are private", "privacy-preserving" |
| "It supports these controls" ([STANDARDS_MAPPING](../security/STANDARDS_MAPPING.md)) | "Compliant", "certified", "satisfies the EU AI Act" |
| "TinyLlama is prepared" | "It works with TinyLlama" |

## How to check a claim

1. Find the row and open its evidence. For RESULTS, follow the link to the manifest: it names the commit, the
   settings, the seeds and the hash of every file.
2. `make thesis` makes every table and figure again from the runs, and fails when one has no manifest
   ([MANIFEST_INDEX](../results/MANIFEST_INDEX.md)).
3. When a number changes, change it here, in the README, in the [demo runbook](DEMO_RUNBOOK.md) and in the
   [viva pack](VIVA_PACK.md).

The report and the slides of the team are not in this repository. Before they are handed in, go through them
sentence by sentence with this table: **not done yet**.

## Changelog

- 1.1.1 (2026-12-31): how fast the answers came on 2026-12-31.
- 1.1.0 (2026-12-28): claim 32 with its figures.
- 1.0.0 (2026-12-27): first version (P7-06).
