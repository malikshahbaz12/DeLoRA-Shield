---
title: From the laboratory to a real network
status: living
owner: Shahbaz
version: 1.3.1
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# From the laboratory to a real network

What is still missing before DeLoRA-Shield can run with real people, real nodes and a public chain; how to do
each part; and how to see that it works. Facts about outside services were checked on 2026-12-25 and can
change: look again before you rely on them.

## 1. Where the project stands

| Part | State |
|---|---|
| Firewall Stage 0 and Stage 1 | works; held-out recall 66.7 / 87.5 / 94.4% at 20 / 40 / 60% attackers, no false alarm in 300 honest updates |
| Stage 2, the only stage that can **Block** | code and tests complete; its values are not fitted, so **no real client can be Blocked or slashed today** |
| Nodes on other computers | built; one trial round on one computer; never tried with two |
| Contracts | 76 tests pass; not audited; on no public network |
| Bridge | tested on local chains, up to the slash |
| Server set-up | containers, HTTPS, accounts, backups, monitoring; never installed by an outsider |
| TinyLlama | code ready, never trained; needs an NVIDIA GPU |

### What "slash a real client" needs

Four things have to be true. The first is missing, and the third waits for test ETH.

| | Needed | Today | Section |
|---|---|---|---|
| 1 | a policy that can Block | Stage 2 not fitted | [3](#3-a-real-block-fit-stage-2) |
| 2 | the stake belongs to the node's owner | **built**, tried on a local chain | [4](#4-the-nodes-own-wallet) |
| 3 | contracts on a public network | script ready and simulated against the live network | [2](#2-the-first-slash-on-the-public-test-network) |
| 4 | several rounds with the same attackers | live runs can do it | [3](#3-a-real-block-fit-stage-2) |

This gives three steps, each one a result that can be shown:

- **Step A**: a slash on the public network with generated updates (label: Simulated). Possible now.
- **Step B**: a slash decided by trained updates of corrupted nodes. Needs Stage 2.
- **Step C**: the same with the stake of a node owner's own wallet. The code is there; with real updates it needs Stage 2.

## 2. The first slash on the public test network

### Which network

Arbitrum Sepolia, chain 421614, as the proposal says. On 2026-12-25 it answered and made a block every 0.26
seconds. It depends on Ethereum Sepolia, which is to be replaced: the Ethereum Foundation's developers
[proposed in May 2026](https://ethereum-magicians.org/t/sepolia-testnet-replacement-sunsetting/28647) to shut it
down in the second or third quarter of 2027. An older plan said September 2026; Sepolia was
[upgraded in October 2026](https://github.com/eth-clients/sepolia) and
[ethereum.org](https://ethereum.org/developers/docs/networks/) still lists it. **Do this step in the coming
months**, and save the transaction links and pictures for the report: they may disappear with the network.

### What was checked without sending anything

The deploy script was simulated against the live network on 2026-12-25: 8.9 million gas, about 0.0004 test ETH.
This found one fault, now corrected. On Arbitrum a contract sees the block number of the *parent* chain, so
the address file named block 12,409,865 instead of about 340,905,000, and the bridge would first have searched
more than 300 million blocks for events.

### Steps

1. **Test ETH.** About 0.02 for the operator and 0.005 each for reporter, arbiter and governor is plenty at
   today's fees. The [Arbitrum documentation](https://docs.arbitrum.io/chain-info#faucet-list) lists the
   faucets. Several ask for a small balance of real ETH;
   [L2Faucet](https://l2faucet.com/arbitrum) is reported to check the device instead, and the
   [PoW faucet](https://sepolia-faucet.pk910.de/) gives Ethereum Sepolia ETH, which the
   [Arbitrum bridge](https://bridge.arbitrum.io/) moves over. Never buy test ETH.
2. **Keys, contracts, settings.** Follow [BRIDGE_RUNBOOK, section 8](BRIDGE_RUNBOOK.md#8-the-public-test-network).
   Use new keys that never held money. For a laboratory test one person may keep all of them; say so in the
   report.
3. **A better connection.** The public address has
   [no promise of availability](https://docs.arbitrum.io/chain-info#sequencer-endpoint-behavior). For more than
   a trial, put the address of a provider (free account) into `DELORA_BRIDGE_RPC_URL`.
4. **Rehearse.** With the bridge's settings in the environment:

   ```bash
   .venv/bin/python -m delora_bridge run            # first terminal, stays open
   .venv/bin/delora-bridge rehearse --rounds 3      # second terminal, same settings
   ```

   The third round Blocks its attackers and is reported. The report stays open for three days, then the
   bridge carries out the slash. The computer may be off in between; start the first command again
   afterwards.
5. **Show it to everyone.** Put the contracts' source on [Arbiscan](https://sepolia.arbiscan.io/) with
   `forge verify-contract`, commit `delora-contracts/deployments/421614.json`, and set
   `DELORA_API_CHAIN_ID=421614` with the RPC address for the API ([CONFIGURATION](CONFIGURATION.md)).

**It works when** the page Chain and ledger says Arbitrum Sepolia, `delora-bridge verify` passes for each
round, and the explorer shows `StakeSlashed` and `SlashingFinalized`.

### Files on IPFS

Optional. Make a Pinata key that may only upload, save it to a file, and set `DELORA_BRIDGE_STORE=pinata` and
`DELORA_BRIDGE_PINATA_JWT_FILE`. The program uses the address and fields of
[Pinata's present documentation](https://docs.pinata.cloud/api-reference/endpoint/upload-a-file). The
[free plan](https://docs.pinata.cloud/account-management/limits) holds 1 GB and 500 files; with 20 clients that is
about 23 rounds. Published updates are public for good.

## 3. A real Block: fit Stage 2

Stage 2 Blocks a client that Stage 1 quarantined in this round and that kept pushing in the same direction for
`k` rounds. The values must come from trained development runs, never from guesses.

1. **Train the 12 development runs.** On the laptop's processor this takes 10 to 15 hours; it needs no GPU.
   Charger connected, lid open. All details: [hand-over file](../process/handover/P3-05.md).

   ```bash
   make p3-05-dev-local            # in the background, at the present commit
   ```

2. **Import and fit**, a few minutes:

   ```bash
   for z in runs/_incoming/p3_05_s2dev_*.zip; do .venv/bin/delora-admin import-run "$z"; done
   make p3-05-stage2-fit           # writes policies/stage2.yaml, version 0.9.0
   ```

3. **Freeze the plan before looking at held-out data.** Fill in the values in the
   [pre-registration](../results/prereg/p3-05-stage2.md) and set it to frozen.
4. **Finish P2-07 and score once.** `make p2-07-local` (about 23 hours on the laptop for the firewall runs, seed
   14 is paused), then `make p3-05-stage2-heldout`. Until then a Block may be shown, but **no rate may be
   claimed**.
5. **Use the policy in a live run.** Start the API and the worker with `DELORA_API_ACTIVE_POLICY=stage2.yaml`.
   Make a live run with more rounds than `k`, five honest nodes and three corrupted ones
   ([LIVE_NODES](LIVE_NODES.md#add-corrupted-nodes)), and attach it before the first round ends:

   ```bash
   .venv/bin/delora-bridge attach --run RUN
   .venv/bin/python -m delora_bridge run
   ```

**It works when** a corrupted node is Quarantined in the first rounds, Blocked later, and its stake is gone after
the dispute window.

**It may not work the first time.** The fit uses 20 clients; a live run of eight is outside what was measured.
A lone attacker is not found at all, and Stage 1 misses noise and reversed updates
([LIMITATIONS](../LIMITATIONS.md)). If nobody is Blocked, report that; do not lower a threshold until it fits.

## 4. The node's own wallet

Built on 2026-12-27 ([ADR-025](../architecture/adr/ADR-025-node-owned-wallets.md)). In a live run with **own
wallets** each owner holds the key and puts up the stake; the bridge sends nothing in their name. How to do it:
[LIVE_NODES](LIVE_NODES.md#nodes-with-their-own-wallets).

| | Who | What |
|---|---|---|
| 1 | owner | makes an encrypted key file, receives test ETH and DLORA, deposits at least 100 DLORA |
| 2 | node | proves once, with a signature, that the address is its own |
| 3 | bridge | opens the round on the chain |
| 4 | node | trains, sends the **commitment** to the chain, then uploads the file |
| 5 | node | **reveals** hash and salt after the commit window |
| 6 | server | judges only updates that were revealed and whose file has the revealed hash |
| 7 | bridge | reports Blocked addresses; anyone can carry out the slash after the dispute window |

**Reveal comes before judging.** The contract accepts a report only against clients that revealed. If the server
judged first, an attacker could simply not reveal and keep the stake. In this order a node that stays silent is not
merged and gains nothing.

**It was shown** on a local chain with generated updates and the rehearsal policy: the owner's own stake was taken.
With trained updates it needs [Stage 2](#3-a-real-block-fit-stage-2), as every Block does.

**A stake must cost something.** On the test network the token is free, so a slashed owner can return with a new
address. An Operator has to admit every node by hand.

## 5. No single judge

Built on 2026-12-27 ([ADR-026](../architecture/adr/ADR-026-validators.md)). Contracts that are deployed with
validators take a report only with the signatures of more than half of them. Each validator downloads the round,
runs the firewall on its own computer with a policy its owner chose, and signs only when it comes to the same
verdicts. How to do it: [BRIDGE_RUNBOOK, section 10](BRIDGE_RUNBOOK.md#10-validators).

**It was shown** on a local chain: with two of three validators the slash goes through, and a dishonest operator
could not have an honest node slashed.

**It is worth something only when the validators are different people** with different computers. Three programs of
one person are one judge. Still open, as the decision record says: validators trust the server's class
references, and they are chosen by the operator.

Processors can round differently in the last digits, which is why validators compare verdicts exactly and scores
within 0.001. This was not tried yet on two kinds of computer: do it before validators decide anything.

**Every round is sealed** ([ADR-028](../architecture/adr/ADR-028-round-seals.md)), also one in which nobody is reported.
The bridge writes the hash of the verdicts to the chain before it does anything else with them. If somebody changes a
verdict later, `delora-bridge verify` and the page Chain and ledger show it, and nobody is reported on it. On a chain that
the operator runs alone this proves little; it needs the public one.

## 6. Put it on a server

1. **Computer.** A Linux server with 8 GB of memory (16 GB is more comfortable when it also merges), 4 cores,
   50 GB of disk and ports 80 and 443. Ask the university first. Student offers of cloud companies change often:
   one guide says that
   [DigitalOcean left GitHub's student pack in 2026](https://capitalandcompute.net/blog/github-student-developer-pack-2026/),
   so look at [the pack](https://education.github.com/pack) itself.
2. **Name.** A domain that points to the server, so that Let's Encrypt can give a certificate.
3. **Install** ([INSTALL](../../INSTALL.md#a-server-for-a-team)):

   ```bash
   make server-env SITE=shield.example.org TLS=you@example.org
   make up-server WITH=observability
   ```

   Then create the first Admin, who has to set up a second factor at the first sign-in, and set `DELORA_LIVE_ENABLED=1` in `deploy/.env`.
4. **Bridge.** The containers' bridge knows only the local chain. For the test network start it by hand, best on
   another computer than the web server, under a program that restarts it.
5. **Before others use it:** restore a backup once on that server ([BACKUP](BACKUP.md)), and let
   somebody outside the team install the project from INSTALL alone.
6. **Two computers.** One server and one other computer with a node, each with its own data. This is the first
   proof that the nodes are really separate, and it costs nothing.

**It works when** four nodes on at least two computers finish three rounds, and one of them survives a lost
connection and a restart.

## 7. Everything that is missing, in order

"You" means the team: accounts, keys, computers and decisions that no program can take over.

| # | What | Who | Needs | Done when |
|---|---|---|---|---|
| 1 | Stage 2 development runs and fit ([hand-over](../process/handover/P3-05.md); the whole way was rehearsed on 2026-12-27) | computer | 10 to 15 h of the laptop | `policies/stage2.yaml` 0.9.0 exists |
| 2 | Slash on Arbitrum Sepolia, step A ([hand-over](../process/handover/P6-01.md)) | you | test ETH, 3 days of waiting | `SlashingFinalized` on the explorer |
| 3 | Two computers | you | a second computer | three rounds finished |
| 4 | Slash from trained updates (steps B and C) | both | 1, 2 | a corrupted node is Blocked and its owner slashed |
| 5 | P2-07 and the held-out score | computer | about 23 h or more | results of P2-07 and P3-05 in RESULTS |
| 6 | TinyLlama | you | PC with NVIDIA GPU, `scripts/lab_pc/setup.sh` | P1-01, P1-08 and P1-11 done |
| 7 | Server with a public name, and an installer from outside ([hand-over](../process/handover/P6-09.md)) | you | server, domain | outsider installs it alone |
| 8 | Lone attackers, noise, reversed updates | research | new rule, own pre-registration | recall measured on held-out data |
| 9 | Privacy of updates | research | see below | leakage measured |
| 10 | Speed on the server that will be used: on the laptop 95% of the answers to 50 readers came within 110 ms on one day and 244 ms on a busier one, the aim is 300 ms ([PERFORMANCE](PERFORMANCE.md)) | you | 7, then `make drill` there | aim met on the server |
| 11 | Licence ([facts for the decision](../process/handover/P6-11.md)) | you | a decision | file `LICENSE` in the repository |
| 12 | Review of the contracts by others | you | supervisor, then a professional | findings closed |

Done since the first version of this list: the node's own wallet, several validators, the seal of every round on the
chain, the second factor at sign-in, a test that fires each alert, a rehearsed restore on SQLite and PostgreSQL, and a
server that was put under load and broken on purpose ([PERFORMANCE](PERFORMANCE.md)).

**About 8.** A lone attacker can be compared only with itself over time, or by testing its update on a small public
test set. [Templar](https://tokenintel.org/learn/protocols/decentralized-training-landscape.html) scores each
update by how much it lowers the loss. That costs one evaluation per update and does not find a hidden trigger, so
it adds to the firewall and does not replace it.

An attacker who knows the rules belongs here too. [Fenaux and others](https://arxiv.org/abs/2509.08089) (2026) break
defences that only look for outliers, and hold against the same attacker by adding a second step after the merge: the
new model is trained a little more on clean texts, which removes what slipped through. Their tests are on image models.
The coordinator here already has clean texts, so this is the most promising addition to the firewall. First, P3-05 has
to measure how large the gap is.

**About 9.** Texts stay on the node, but an update can reveal them: [Chen and others](https://arxiv.org/abs/2601.17533)
(2026) rebuild training texts almost completely from the gradients of LoRA adapters. Noise on the updates
(differential privacy) lowers accuracy and hides attackers too. Secure aggregation hides single updates, which
the firewall must see; [two servers that do not work together](https://arxiv.org/abs/2006.04747) can join both, at the price
of a second operator. The honest position for now: say it in the node owner's terms, and accept no confidential data.

## 8. Why not real money

The bridge accepts chains 31337 and 421614 and no others, on purpose. Before a token with value, all of this has to
be true:

- the contracts were audited by a professional company;
- the rate of false Blocks is measured on held-out data. "0 of 300" still allows about 1% (95% bound), and a
  false Block takes the **whole** stake;
- several independent validators decide, and appeals are judged by people who are not the operator;
- a lawyer has looked at it. Pakistan's Virtual Assets Act 2026 has
  [a licence regime and penalties](https://www.theblock.co/news/regulation/2026-03-06-pakistan-parliament-passes-virtual-assets-act-formalizing-crypto-regulatory-authority-392665)
  for unlicensed services; how it treats a stake like this one was not clarified here.

For the project's aim, a public test network shows the same behaviour as a network with money: public
transactions, separate keys and a penalty that nobody can undo.

## Changelog

- 1.3.1 (2026-12-31): how fast the answers came on 2026-12-31.
- 1.3.0 (2026-12-28): speed measured on a server in containers; what is left of row 10 is the real server.
- 1.2.0 (2026-12-27): the seal of every round; hand-over pages for what only the team can do; what recent papers say
  about lone or adaptive attackers and about privacy.
- 1.1.0 (2026-12-27): own wallets, validators and the second factor are built; the list is shorter.
- 1.0.0 (2026-12-25): first version.
