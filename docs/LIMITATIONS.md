---
title: Limitations
status: living
owner: Shahbaz
version: 1.5.0
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Limitations

What DeLoRA-Shield does not do, does not prove, or does badly. Read this before you rely on a verdict
or repeat a number. The figures come from [RESULTS](results/RESULTS.md); where the two differ, RESULTS is
right.

## The experiments are a simulation on one computer

- Every result in RESULTS comes from rounds where one computer played all the nodes, one after the other
  (`SINGLE_HOST_SEQUENTIAL_SIMULATION`; the console shows this next to each run). The training is real,
  the data is real, the network between the nodes is not there.
- The results cover one model (DistilBERT), one data set (AG News), 20 nodes, mostly one round, and three
  seeds per case. With 12 to 36 attackers per case the intervals are wide.
- **The intervals are even a little too narrow.** They treat each attacker as a separate observation, but the
  attackers of one round are caught or missed together. At 20% all four were caught in two rounds and none in the
  third, although each of them scored higher than every honest node. So 66.7% stands for three rounds, not for
  twelve independent attackers.
- TinyLlama is prepared but has **never been trained** in this project. It needs an NVIDIA GPU. Its policy
  (0.6.0) only measures and stops nobody.
- Runs with nodes on other computers ([LIVE_NODES](ops/LIVE_NODES.md)) are built. One round with eight nodes
  has worked, with all of them on one computer; **two computers have not been tried**. No result in RESULTS
  comes from such a run.

## What the firewall misses

The active policy is 0.3.0.

| Situation | What happens |
|---|---|
| A ring of attackers with the same backdoor, 20% of the nodes | 66.7% caught. The aim was 80%: **not met** |
| The same, 40% and 60% | 87.5% and 94.4% caught |
| The same at 40%, with very different data on every node (alpha 0.1) | 54.2% caught, and after one round the backdoor works in 14.6% of the cases. **Multi-Krum does better there**: 2.1%, when it is told how many attackers there are |
| Attackers that send random noise | 0% caught by policy 0.3.0. Policy 0.4.0 catches all of them at 20% and 40% and none at 60%, and stops 3.0% of the honest nodes in rounds without an attack |
| Attackers that reverse their update | 0% caught by policy 0.3.0, 4% to 8% by policy 0.4.0 |
| One attacker alone | not looked for: Stage 1 finds groups that are too similar to each other |
| Attackers that know the rules and adapt | written as an attack (ADR-022), not measured yet. Expect it to work at least in part: [Fenaux and others](https://arxiv.org/abs/2509.08089) (2026) break defences that only look for outliers, as Stage 1 does, often with a single attacker that stays close to the average |
| A round with fewer than 4 valid updates | Stage 1 does not run. The files are checked for their format and are otherwise allowed. In a live run nothing is merged then |

- **The proposal's aim "attack success below 1%" at 40% attackers is not measured in the way it asks**, over
  several rounds with the firewall in the loop (P2-07 is prepared and paused). After one round, attack
  success was 3.3% with the firewall and 6.5% with plain averaging.
- **Nobody is blocked today.** BLOCK needs Stage 2, the memory over rounds. Its code is written, but no
  policy with it is published, because its thresholds wait for their own experiment (P3-05). Until then
  the strongest verdict of the scores is QUARANTINE.

## What a verdict means

A verdict is a statistical judgement about one update in one round. It is not a proof, and it says nothing
about the person who sent the update.

- An honest node with unusual data can be put in QUARANTINE. It was never seen with policy 0.3.0 in 300
  honest updates; the 95% interval still reaches 1.3%.
- An attacker can get ALLOW, see the table above.
- "Suspected attack" describes the pattern of an update that was stopped, and only policies with attribution
  rules (0.5.0) give it. In the held-out rounds it named 77.8% of the backdoors, a third of the noise and none
  of the reversed updates.
- The thresholds were set for DistilBERT with this LoRA shape. For another model or another shape they have
  to be measured again.

## Privacy

Texts stay on the node; only the update leaves it. **That does not make the update private.**

- [Chen and others](https://arxiv.org/abs/2601.17533) (2026) rebuilt training texts almost completely from the gradients
  of LoRA adapters, for BERT among other models. Our nodes send the change after a whole pass over their data and not
  single gradients. How much can be read from that was **not measured** here.
- The operator receives every update in the clear, and has to: Stage 1 compares single updates. Hiding them (secure
  aggregation) would hide attackers too. [Protocols with two servers](https://arxiv.org/abs/2006.04747) join both; none is
  built here. No noise is added to the updates.
- So take part only with texts that the operator may see, and accept no confidential data from others.

## Nodes on other computers

- A node's key is all that proves who it is. Whoever has the key is that node.
- What a node says about its data, its number of texts and its training time is not checked.
- Someone who controls more than half of the nodes, or who opens many accounts, is only stopped as far as
  the table above says. Keys are given out by hand for that reason.
- The operator's computer sees every update and decides. The project removes the need to share data, not
  the need to trust the operator.

## The chain

- **The contracts are not deployed on a public network and have not been audited.** They passed their own
  tests and a static check; that is not an audit ([CONTRACTS](architecture/CONTRACTS.md)).
- The bridge, which carries the verdicts to the contracts, has only run on **local chains**. The steps for
  the public test network were tried on a local chain with the same settings, not on the network itself.
- **No real client has lost stake.** Nobody is Blocked today (see above), so every real round closes without a
  report. The slash that can be shown comes from a rehearsal: generated updates, judged by the real firewall
  under a policy that no real run uses, marked Simulated.
- In the lab the bridge holds the wallets of all clients and acts for them after the round was judged. So those
  rounds show how stake is taken and shared, but not that independent people stake, and not that a commitment
  keeps a client from copying another one's update.
- Live runs with **own wallets** ([ADR-025](architecture/adr/ADR-025-node-owned-wallets.md)) do that: the owner holds
  the key and stakes before training. This was tried only on a local chain, by one person, with generated updates.
  The test token is free, so a slashed owner can come back with a new address.
- Whoever controls the bridge's computer while it runs can act as operator, reporter and every client.
- Only hashes go on the chain. Uploading the files to IPFS (Pinata) is written and was never tried with an
  account.
- Every round that the bridge settles is **sealed** ([ADR-028](architecture/adr/ADR-028-round-seals.md)): the hash of its
  verdicts stands on the chain, and nobody can change it. That proves that the verdicts were not changed later. It does
  not prove that the firewall was run honestly, and on a chain that the operator runs alone it proves little.
- The contracts cannot see whether an update was poisoned. They trust one **reporter**, who signs what the
  firewall said. A reporter can accuse wrongly; an **arbiter** can cancel that. Reporter and arbiter together
  can take an honest node's stake.
- Contracts deployed with **validators** ([ADR-026](architecture/adr/ADR-026-validators.md)) need more than half of them
  instead of one reporter. Validators judge the round again, but they use the server's class references, sign the
  merged model's address without checking it, and are chosen by the operator.
- The token is a test token without value.

## Running it

- One API process on one processor core, with one database. On the development laptop 95% of the answers came within
  56, 110 and 341 ms for 10, 50 and 100 readers on one day and within 117, 244 and 722 ms on a day when more was running;
  the aim was 300 ms with 50 ([PERFORMANCE](ops/PERFORMANCE.md)). When all 50 pages follow the same run, it is 342 ms
  ([ui/PERFORMANCE](ui/PERFORMANCE.md)). No other computer was measured. Hundreds of readers need several processes, which
  are not built ([ADR-029](architecture/adr/ADR-029-many-open-pages.md)).
- The longest time under observation was 45 minutes of light use, in which memory did not grow
  ([PERFORMANCE](ops/PERFORMANCE.md#memory-over-time)). Days or weeks were not tried.
- The local practice chain keeps every round in memory. It has room for about 550 rounds of 20 clients; then it has to be
  [begun anew](ops/BRIDGE_RUNBOOK.md#5-the-chain-does-not-answer).
- Without accounts (local mode) it answers only to the computer it runs on. With accounts, a second
  factor (codes of an authenticator app) is asked of Admins on new servers; it does not stop a fake sign-in page that
  passes the code on at once ([ADR-027](architecture/adr/ADR-027-second-factor.md)).
- The log of verdicts is only ever appended to by the program, but it is a normal file: someone with access
  to the computer can change it. For a round that the bridge has settled the change shows, because its verdicts no
  longer fit the seal on the chain. For all other runs nothing would show it.
- The container images contain the CPU version of PyTorch. Training TinyLlama happens outside them
  ([COLAB](process/COLAB.md)).
- The console is made for a desktop browser. It stays usable down to 320 px, but tables scroll sideways. It is tested in
  Chromium (which Chrome and Edge use) and Firefox, not in Safari.

## Models and data

The AG News data set names no licence and is offered for research and other non-commercial use. See the
[model card](ai/MODEL_CARD.md) and the [notices](../THIRD_PARTY_NOTICES.md).

## No claim of compliance

The project uses OWASP ASVS Level 1, WCAG 2.2 AA and similar documents as checklists. Nobody outside the
project has tested, audited or certified it against any of them.

## Changelog

- 1.5.0 (2026-12-31): the longest time under observation, and the room of the local practice chain.
- 1.4.1 (2026-12-30): the browsers the console is tested in (Q-18).
- 1.4.0 (2026-12-28): speed measured on a server in containers.
- 1.3.0 (2026-12-27): privacy of updates and adaptive attackers with sources; attackers of one round are not
  independent observations; Multi-Krum is better at alpha 0.1 (P7-01); what the seal of a round proves.
- 1.2.0 (2026-12-27): own wallets, validators, second factor, speed measured again.
- 1.1.1 (2026-12-25): a live round that could not be compared is not merged.
- 1.1.0 (2026-12-24): the chain: what the bridge does and does not show (P5).
- 1.0.0 (2026-12-24): first version (refinement Phase 6).
