---
title: User guide
status: living
owner: Shahbaz, Waqar
version: 1.1.0
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# User guide

What you can do with DeLoRA-Shield, and how, step by step. For everybody who opens the console, whether you
only read results or run the experiments yourself.

- Not installed yet? [INSTALL](../../INSTALL.md), then come back.
- What each part of each page means, with pictures: [UI_GUIDE](../ui/UI_GUIDE.md).
- You look after a server: [ADMIN_GUIDE](ADMIN_GUIDE.md).

**The idea in four sentences.** Many people train one language model together, and each sends only a small change
of it, a *LoRA update*. The firewall compares the updates of a round with each other before they are merged. Updates
that are too similar in a direction that ordinary data does not explain are left out. The console shows
what it decided, why, and how often it was right.

## Which of these are you?

| You are | You can | Where |
|---|---|---|
| **Viewer** | read every page except Policy and the pages for administration | console |
| **Analyst** | also open session reports, export files, save table views | console |
| **Operator** | also start quick runs, build scenarios, run sessions and comparisons, create live runs and give keys to nodes | console |
| **Admin** | also manage accounts, read the activity log, the Policy page and the System page | console |
| **Owner of a node** | train on your own data and send your update; hold your own wallet and stake | your own computer: [LIVE_NODES](LIVE_NODES.md#run-a-node-on-your-own-computer) |
| **Validator** | judge a round again and sign the report, or refuse to | your own computer: [BRIDGE_RUNBOOK](BRIDGE_RUNBOOK.md#10-validators) |
| **Arbiter** | decide an appeal against a report | your own computer, never a web page: [task 6](#6-appeal-against-a-report-and-decide-it) |

On your own computer (`make up`) there is no sign-in, and you are the Admin. On a server you sign in; the page
shows only what your role can do, and the server checks every request again.

## The pages, and the question each one answers

| Page | Question | The number that matters | Where it comes from |
|---|---|---|---|
| Overview | How was this round judged? | clients per verdict, Stage 1 time | `round_result.json` of the round |
| Spectral | Why were they stopped? | each client's score and the threshold | the same file; the picture is worked out from the updates |
| Clients | What happened to one client? | verdict, scores, reasons, history | the audit log of the run |
| Model | How was the new model made? | who reached it, who did not | the files of the round and their hashes |
| Attack monitor | Did it catch the attackers? | attackers caught, honest clients flagged | verdicts compared with what the simulator did; only for simulated runs |
| Audit log | What was recorded? | one line per verdict | `audit.jsonl`, which is only ever added to |
| Studio | What if somebody attacked like this? | recall, precision, honest false alarms, each with its count and interval | the session's rounds and the roles you gave |
| Live nodes | Who is taking part right now? | who has sent, who is still training | the nodes themselves |
| Benchmarks | Does it reach its aims? | measured value beside the aim | the published results; never a quick run |
| Policy | Which rules decided? | the thresholds of each version | the files in `policies/` |
| Chain and ledger | Who lost stake, and why? | stake before and after, the hash of the evidence | events of the contracts |

Point at any number to see its source. A missing number is a dash with a reason, never a guess.

## Tasks, step by step

Every task below was done as written on 2026-12-27, in an installation made with `make up WITH=chain`
([how it was tried](#how-this-guide-was-tried)). Your numbers can differ: a quick run draws new data for another
seed.

Commands are for one computer. First, in the project folder:

```bash
C="docker compose -f deploy/compose.yml --profile local"
```

On a server write `--profile server` instead, and `api`, `worker`, `bridge` instead of `local-api`,
`local-worker`, `local-bridge`.

### 1. A first round in five seconds

*Operator.* Open **Studio**, then **Quick run**.

1. **Mode**: choose *Fast preview (synthetic)*. The updates are generated then, and the firewall that judges them is
   the real one. *Real training* trains every client on real texts and takes minutes per round.
2. Leave the rest: a backdoor, 10 clients, 40% attackers, 2 rounds.
3. **Start run**.

*You see:* **Finished** after about five seconds, 12 updates allowed and 8 in quarantine. **Open in Overview**
leads to the round.

*What it means:* four attackers sent an update in each of two rounds, and all eight were left out. It is a preview:
it shows how the console works and is never a result.

![Quick run](../ui/screenshots/lab.png)

### 2. Build your own attack and run it

*Operator.* You decide who attacks, how and from when. The firewall is not told.

1. **Studio**, **New scenario**. Mode *Fast preview (synthetic)*, a name, 6 rounds, **Save**.
2. **Add honest nodes**: 12, **Add nodes**.
3. **Add Sybil ring**: 8 members, *Starts attacking at round* 3, **Add ring**. The ring behaves well for the first
   three rounds.
4. **Start session**, then **Run to end** (or **Run round**, to watch each one).

*You see:* rounds 0 to 2, nobody stopped. Rounds 3 to 5, all eight stopped. The scoreboard says recall 50.0%
(24 of 48, interval 36.4 to 63.6%), precision 100%, honest clients left out 0 of 72 (0 to 5.1%).

*What it means:* the firewall reacts in the first round of the attack. Recall is only half because a sleeping
attacker counts as one that was not caught, although it did nothing yet.

5. **Report** opens a page to print or to save as PDF, with every verdict and every hash.

![A finished session](../ui/screenshots/studio-session.png)

### 3. Follow one verdict to its reason

*Viewer.*

1. Choose the run at the left of the top bar (or press **r**) and a round in which somebody was stopped.
2. **Attack monitor** shows every client in every round. Select a red or amber mark.
3. The drawer says it in words: *"This update is unusually similar to its nearest peers' updates"*, with the
   score, the threshold and the place among all clients (here 0.913 against 0.250, second highest of 20).
4. **Audit log** has the same verdict as a record, with the hash of the policy that decided. **Export JSONL**
   (*Analyst*) saves the records exactly as the firewall wrote them: 120 lines for 20 clients and 6 rounds.

![A client's drawer](../ui/screenshots/clients-drawer.png)

### 4. Compare with doing nothing

*Operator.* In your scenario, press **Compare aggregators**. The same nodes, the same data and the same seed go through
plain averaging, coordinate median and trimmed mean without a firewall, and through the firewall.

*You see:* without the firewall 48 of 48 malicious updates were merged; with it, 24 of 48, the ones of the three
quiet rounds.

*What it means:* a fast preview compares only who was merged. How much an attack harms the model needs real training;
those numbers are on **Benchmarks** and in [RESULTS](../results/RESULTS.md).

![A comparison](../ui/screenshots/studio-comparison.png)

### 5. See a slash, and read it

*Operator of the computer.* A slash takes a client's stake on the chain. With today's policies no real client can be
Blocked, so nobody can lose stake in a real round. A rehearsal shows the whole way with generated updates:

```bash
make up WITH=chain                              # once: starts a local chain and the bridge as well
$C --profile chain exec local-bridge delora-bridge rehearse
```

1. Open **Chain and ledger** and select the run *Chain rehearsal*. It fills in by itself: hashes are committed, then
   shown, then the round is judged on the chain. If other runs were finished just before, they come first.
2. After about a minute the third round says **"4 clients lost 400 DLORA"**.
3. Read one line from left to right: the hash the client sent, the update it showed, the firewall's verdict, the
   report, the stake (100 to 0). An honest client goes from 100 to 133.333: half of the lost stake is burned, half
   is shared out.
4. Under **Evidence** the hash of the verdict table, worked out in your browser, stands beside the one that was sealed on
   the chain and the one in the report. All three have to be equal. The same check from the terminal:

```bash
$C --profile chain exec local-bridge delora-bridge verify --run RUN --round round-002
```

*You see:* `All 16 checks passed.`

![Chain and ledger](../ui/screenshots/chain-ledger.png)

### 6. Appeal against a report, and decide it

*The reported client, then the arbiter.* While a report is open, its client can object: 20 seconds on the local
chain, three days on the public test network. The number of the round is the one on the chain.

```bash
B="$C --profile chain exec local-bridge delora-bridge"
$B appeal --round 21 --client client-01 --reason "My data are unusual, not poisoned."
$B resolve-appeal --round 21 --uphold       # the client is right: nobody of this report loses stake
$B resolve-appeal --round 21 --reject       # or: the report stands, and the slash goes on
```

*You see:* after `--uphold` the round ends as **cancelled**; after `--reject` as **slashed**.

The reason stands on the chain for everybody and for ever: no names, nothing private. The arbiter decides on
their own computer with their own key; there is no button for it anywhere, on purpose. What to look at before
deciding: [BRIDGE_RUNBOOK, section 6](BRIDGE_RUNBOOK.md#6-an-appeal).

### 7. Bring in a run from another computer

*Operator of the server.* Training on a GPU happens elsewhere. On that computer
`sh scripts/lab_pc/pack_bundle.sh runs/NAME` makes `runs/NAME.zip` and prints its sha256. On yours:

```bash
sha256sum NAME.zip                                          # the same as the other computer printed?
$C cp NAME.zip local-api:/srv/delora/backups/NAME.zip
$C exec local-api delora-admin import-run backups/NAME.zip
```

*You see:* `imported NAME: 32 files, …`. The run appears in the list with the tag **Replay**: every number comes from
its files, nothing is live. A file that was damaged on the way is refused with its name, and importing the same
bundle twice changes nothing.

A bundle holds one run of several rounds (`round-000`, `round-001`, …). The bridge does not settle an imported run by
itself: its rounds were judged before.

### 8. Save everything, and get it back

*Operator of the server.*

```bash
$C exec local-api delora-admin backup                       # writes backups/delora-backup-TIME.tar.gz
```

To go back to it:

```bash
$C --profile chain stop local-bridge                        # only if you started it with the chain
$C stop local-api local-worker
$C run --rm --no-deps local-worker delora-admin restore backups/delora-backup-TIME.tar.gz --dry-run
$C run --rm --no-deps local-worker delora-admin restore backups/delora-backup-TIME.tar.gz --yes
make up                                                     # with the chain: make up WITH=chain
```

*You see:* `--dry-run` lists every table with its rows now and after, and changes nothing. After `--yes` a scenario that
had been deleted since the backup was there again.

The backup holds the database, not the files of the runs, and it lies inside the installation: copy both to another
computer ([BACKUP](BACKUP.md)).

### More tasks

| You want to | Read |
|---|---|
| let real computers take part | [LIVE_NODES](LIVE_NODES.md) |
| use the firewall in your own training program | [the example `screen_updates`](../../examples/screen_updates/README.md) |
| see a recorded round as another policy judged it | `.venv/bin/python -m delora_lab.replay e2_holdout/backdoor-r0.4-a0.5-s3 --policy 0.5.0` copies it as a run of its own, here with the suspected attacks. Needs the project's `runs/` folder |
| add people, reset a password or a second factor | [ADMIN_GUIDE](ADMIN_GUIDE.md#people) |
| do something about an alert | [RUNBOOK](RUNBOOK.md#alerts) |
| show the project to somebody in 15 minutes | [DEMO_RUNBOOK](../process/DEMO_RUNBOOK.md) |

## Words

**Verdicts**

| Word | Means | Does not mean |
|---|---|---|
| Allowed (ALLOW) | merged into the model | proven to be honest |
| Quarantined (QUARANTINE) | left out of this round and watched; costs nothing | an attacker; unusual data can look the same |
| Blocked (BLOCK) | suspicious in this round **and** in the same direction over several rounds; reported, and the stake can be lost | happens today: no published policy can block yet |
| Rejected (REJECT) | not a valid update: wrong file, wrong layers, broken numbers, another file than declared | an attack; a faulty program does the same |

**Attacks**

| Word | Means |
|---|---|
| Backdoor | the model behaves normally until a secret word appears in the text, then it gives the attacker's answer |
| Sybil ring | one person behind several clients, all pushing the same way |
| Random noise | an update that means nothing, sent to make the model worse |
| Sign flip | an honest update turned round, to undo what the others learned |
| Adaptive | an attacker who knows the rules and hides below the thresholds |
| Attack success (ASR) | how often the secret word works. High is bad |
| Clean accuracy (CTA) | how often the model is right on normal texts. It stays high in a backdoored model |

**Suspected attack** is shown only under a policy with attribution rules (0.5.0). It says which pattern an update that
was stopped looks like: *backdoor-like*, *noise-like*, *sign-flip-like* or *unknown*, in a *ring* or *alone*
([picture](../ui/screenshots/attacks-suspected.png)). It is an inference and not a proof, it never changes a verdict, and
it cannot say who the person is, what the secret word is or why somebody did it.

**Labels on runs**

| Label | Means |
|---|---|
| Simulated | the simulator, not real people, played the clients |
| Trained | the updates come from real training |
| Synthetic, fast preview | the updates were generated; the firewall is the real one. Never a result |
| Replay | the run was made on another computer earlier and imported |
| Live | nodes send their own updates over the network |

**Numbers**

| Word | Means |
|---|---|
| Recall | of all updates of attackers, the share that was left out |
| Precision | of all updates that were left out, the share that came from attackers |
| Honest false alarms | of all honest updates, the share that was left out |
| Interval (95%) | the range that fits the data. "0 of 72" can still be up to 5.1% |
| Threshold | the line a score has to pass. It was set on honest rounds before the attacks were run |
| Stake, DLORA | the deposit a client puts on the chain. A test token without value |

## Questions

**Can it stop an honest client?** Yes. In 300 honest updates it did not happen; the interval still reaches 1.3%. That
is why the first verdict is quarantine, which costs nothing and is over with the next round.

**Can an attacker get through?** Yes. With a ring of 20% of the clients, a third of the attackers was allowed. Noise,
reversed updates and an attacker who acts alone are not caught by the active policy.
[LIMITATIONS](../LIMITATIONS.md) has the list.

**Why was nobody Blocked in my run?** Blocking needs Stage 2, the memory over rounds, and its thresholds are still to be
measured (P3-05). Until then Quarantined is the strongest verdict that a score can give.

**Does the firewall see my texts?** No. A node sends its update, about 600 kB of numbers for DistilBERT. An update can
still reveal something about the texts, so take part only with data that may be seen.

**Is this money?** No. The token has no value, the chain runs on your computer, and the contracts were not audited.

**Can I use a result of a quick run in a report?** No. Only what stands in [RESULTS](../results/RESULTS.md) was
planned before, and has its files kept.

**May I use another model?** The thresholds hold for the model they were measured on. Another model needs its own honest
rounds first ([MODEL_CARD](../ai/MODEL_CARD.md)).

**Why does a page not change?** Look at the top bar. *Offline* means that the API does not answer; the pause button
beside **Live** holds every page still; an older round stays on screen until you open the newest.

**Something is broken.** The error message has a request id: give it to your Admin, or look it up in the log yourself
([RUNBOOK](RUNBOOK.md)).

## How this guide was tried

By the developer, on 2026-12-27, on the development laptop, in a browser (Chromium, 1440 × 900) and a terminal, in an
empty installation in containers with the local chain. Everything above that says *You see* was seen there.

| Task | Tried with | Took | Outcome |
|---|---|---|---|
| 1 | 10 clients, 2 rounds, fast preview | 4.5 s | 12 allowed, 8 quarantined |
| 2 | 20 nodes, 6 rounds, fast preview | 2 s for the six rounds | first stopped in round 3, the round in which the attack began |
| 3 | the run of task 2 | | drawer, audit log and export agree |
| 4 | the scenario of task 2, 4 arms | under 10 s | 48, 48, 48 and 24 malicious updates merged |
| 5 | 10 clients, 3 rounds | 68 s after two other sessions | 4 clients slashed, 400 DLORA; 15 of 15 checks |
| 6 | two more rehearsals | report after 24 s | one round cancelled, one slashed |
| 7 | a small two-round run, then the same with one changed byte | 3 s | imported; the changed one refused |
| 8 | 25 tables, 3109 rows | 7 s for the restore | the deleted scenario was back, the chain's record complete |

**Again on 2026-12-31,** with the code of that day in new containers with the local chain. This time a program sent the
same requests and commands; nobody clicked (the browser tests do that):

| Task | Outcome |
|---|---|
| 1 | 10 clients, 2 rounds: 12 allowed, 8 quarantined, 1.3 s |
| 5 | clients slashed; all 16 checks passed |
| 6 | the upheld appeal cancelled its round, the rejected one ended in the slash; 16 checks each |
| 8 | 25 tables, 1712 rows; the deleted scenario was back, all 17 rounds of the chain were there; up again after 31 s |

**Not tried while writing:** real training in the containers (it was tried in the development set-up), a server with
other people, and two computers.

**Still to do:** a teammate goes through all eight tasks from this page alone, without help. Until then the guide
counts as written, not as proven.

## Changelog

- 1.1.0 (2026-12-31): tasks 1, 5, 6 and 8 done again in containers (Q-19).
- 1.0.0 (2026-12-27): first version (P7-09).
