---
title: Viva pack
status: living
owner: Shahbaz, Waqar
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Viva pack

For the two of us, to prepare the defence: the hard questions with short answers, and a demo of eight minutes.
The longer walk-through for visitors is in the [demo runbook](DEMO_RUNBOOK.md).

**How to use it.** Read the answer, close the page, say it in your own words. Each member must be able to answer
every question. Numbers are from [RESULTS](../results/RESULTS.md) of 2026-12-27; if one differs, RESULTS is right.
What may be said at all is in the [claims ledger](CLAIMS_LEDGER.md).

**Three rules for the day**

1. Say the limit before they find it. "We missed our aim at 20%" is stronger than being caught hiding it.
2. Say *caught*, *left out*, *quarantined*. Never *blocked* or *stopped all*.
3. "We have not measured that" is a complete answer. Then say how you would measure it.

## In one minute

> Many people can train one language model together without sharing their texts: each sends only a small change, a
> LoRA update. But nobody checks what is in it. A group that works together can hide a backdoor: the model behaves
> normally until a secret word appears. With 40% attackers and plain averaging, the secret word worked in 99.8% of the
> cases after three rounds, while normal accuracy stayed at 89%.
>
> DeLoRA-Shield is a check before the merge. It compares the updates of a round with each other, after it has removed
> the similarity that ordinary data explains. A coordinated group is still too similar. On rounds that were scored
> once, it caught 87.5% of a ring of 40%, and stopped none of 300 honest updates. At 20% it caught 66.7%, and our aim
> was 80%. So it works for groups, not for everything, and we can show you where it fails.

## Questions about the result

### Why does it catch only 66.7% at 20% attackers?

There were three rounds with four attackers each. In two of them all four were caught, in the third none. In that third
round every attacker still had a higher score than every honest client, but all were below the threshold. The
threshold is high on purpose: it was set so that honest clients with unusual data are left alone. With only four
attackers, each has just three partners to resemble, so the signal is weaker.

*If they go on:* policy 0.4.0 adds a check of the update's size and catches all 12 at 20%. The price: it stops 3.0% of the
honest clients in rounds without an attack. That is why it is not the default.

### Which of your own aims did you not reach?

| Aim | State |
|---|---|
| Catch at least 80% at every share of attackers | missed at 20% (66.7%); reached at 40% and 60% |
| Attack success below 1% with the firewall, over several rounds | not measured. After one round: 3.3% instead of 6.5% at 40% attackers |
| Fine-tune TinyLlama | prepared, not trained: it needs an NVIDIA GPU |
| Block attackers that keep coming back (Stage 2) | written and tested, its thresholds are not measured, so nobody is blocked yet |
| Contracts on Arbitrum Sepolia | tried on local chains only |

### Twenty clients, one data set, three seeds. Is that not small?

Yes. Each number rests on 12 to 36 attackers, so the intervals are wide: 66.7% can mean 39% to 86%. They are even
a little too narrow, because attackers of one round are caught or missed together. What we did instead of more
rounds: the thresholds were fixed first, the test rounds were used once, and the criteria were written down before.
A small honest test says more than a large one that was tuned until it looked good.

### Did you tune it on the test data?

No, and one can check it. Rounds with seeds 0 to 2 were for building; seeds 3 to 5 (5 to 7 without attacks) were scored
once with a policy whose hash is written in the decision record. Our first rule caught **nothing** when we
tested it. We kept that result, found out why, wrote a second rule and tested it on new rounds
([ADR-010](../architecture/adr/ADR-010-stage1-decision-rule.md),
[ADR-012](../architecture/adr/ADR-012-label-skew-projection.md)).

### What is "0 of 300 false alarms" worth?

It means that the true rate is probably below 1.3%. At that upper end, one honest client would still be left out about
every four rounds of 20. That is why the first verdict is a quarantine: it lasts one round and costs nothing.

## Questions about the method

### Why not simply use the median or a trimmed mean?

They remove single extreme values. A ring does not look extreme: it pulls the middle itself. At 40% attackers the
backdoor worked in 95.8% (median) and 98.6% (trimmed mean) of the cases after three rounds. We do use the trimmed
mean, but after the firewall has taken the ring out.

### Why not Multi-Krum? Your table shows that it is as good.

At 40% it is: attack success 2.8%, ours 3.3%. But it must be told how many attackers there are, and we told it 8. It
then throws out 8 clients in every round, also when nobody attacks. At 20% attackers that was a quarter of the honest
ones, and at 60%, where 8 is too few, attack success was 8.7% against our 3.5%. Our rule needs no such number.

*Say this yourself:* when the clients' data differ strongly (alpha 0.1) and 8 of 20 attack, Multi-Krum is clearly better:
2.1% against our 14.6%. Honest clients look odd there, so our rule holds back and catches 54%.

### How do you compare with FedGraph, FLAME and FLTrust?

- **FedGraph** (2026) starts from the same observation: malicious updates resemble each other, honest ones are
  spread out. Its authors report attack success below 10%, 95.5% detection accuracy and 2.33% false
  alarms, on their models and attacks. We did not run it, so we do not say who is better.
- **FLAME** (2022) clusters the updates and keeps the large group. That needs an honest majority; our task was up
  to 60% attackers. Not run.
- **FLTrust** (2021) compares each update with one that the server trains itself. We ran our own adaptation: it left
  out 42% to 48% of the honest clients and none of the backdoor attackers. That says something about our
  adaptation to LoRA, not about the original.

### Then what is new in your work?

One step and one combination. The step: honest clients with the same main topic also resemble each other, and that
fooled our first rule. The coordinator learns the direction of each topic from its own clean texts and removes it
before comparing. That turned 0% into 66.7 to 94.4%. The combination: a check made for LoRA updates, a reason for every
verdict, and a stake that can be lost after several rounds. The spectral idea itself is not ours
([RELATED_WORK](RELATED_WORK.md)).

### What about noise and reversed updates?

The active policy catches neither: 0%. Policy 0.4.0 catches all the noise at 20% and 40% and none at 60%. Reversed
updates are our open weakness: at most 8.3% with any policy. In our rounds they did little damage: the worst case, 60%
reversing, cost about one to two points of accuracy after one round (with plain averaging 87.5% instead of 88.5%).

### What if the attackers know your rules?

Assume that they do. We wrote that attacker: a ring that makes its members look less alike and gives up strength for it
([ADR-022](../architecture/adr/ADR-022-adaptive-attacker.md)). How well the firewall holds is **not measured** yet, and
we expect it to lose something. [Fenaux and others](https://arxiv.org/abs/2509.08089) show that defences which only look
for outliers are easily broken by an attacker who stays close to the average, often a single one. Stage 1 is
of that kind.

### And one attacker alone?

Not looked for. The score compares a client with its three nearest, so it needs a group of four. One client among 20
is diluted by the average, but we did not measure how far that carries.

### Why only LoRA, and does it work for larger models?

LoRA is what makes training together affordable: 0.6 MB per update, where all of DistilBERT would be about 270 MB. It
also makes the check possible, because every number a client may change is looked at; anything else is
refused at the door. The work grows with the adapter, not with the model: Stage 1 takes 0.07 s for 20 clients and 0.19 s
for 60. But the thresholds belong to DistilBERT. For another model they must be measured again, and we have not
done that.

### What does "suspected attack" prove?

Nothing. It says which pattern an update resembles. On test rounds it named 77.8% of the backdoor attackers rightly,
and when it said "backdoor" it was right 56 of 56 times. It named a third of the noise and none of the reversed
updates. It may answer "unknown", it never changes a verdict, and it does not know the secret word.

## Questions about trust, privacy and the chain

### Why a blockchain at all?

New identities are free, so throwing an attacker out does not help: the same person comes back. A stake makes each identity
cost something. The chain adds two things that a database of the operator cannot: whoever changes the verdicts of a round
later is found out, because their hash is sealed there before anything else happens, and the rules for taking a stake
hold for the operator too. If everybody trusts the operator, the
chain is not needed, and the firewall works without it.

### Who decides that somebody loses the stake?

Never one alone. The firewall must say *Blocked*, which needs both stages over several rounds. A reporter signs, or
more than half of the validators, who judge the round again themselves. Then the accused has three days to object. If
they do, an arbiter with another key decides, and if the arbiter does nothing, nobody loses anything. If nobody
objects, the stake is taken.

### And if it hits an honest person?

Then the whole stake is lost, and that cannot be undone. Our verdict is a statistic, not a proof like a double
signature. That is why there is a waiting time. Systems in production make the same difference: the documentation of
Symbiotic calls a slash without a waiting time appropriate
["when fault conditions and evidence are clear and mature"](https://docs.symbiotic.fi/learn/core-concepts/slashing), and
offers a window for a veto beside it. How often we would block wrongly is not measured, so nobody can be blocked
today, and the token has no value.

### Were the contracts audited? Are they deployed?

Not audited, and not on a public network. 76 tests cover every line and branch, a static check (Slither) found nothing
serious, and the whole way from a verdict to a lost stake runs on a local chain. What you see in the demo is that,
with generated updates.

### One coordinator decides. What is decentralized here?

The data and the training. The judgement is central, and we say so. What limits the coordinator: every verdict is recorded
with the policy and the hash of the evidence, and validators can work it out again. What remains: they use the
coordinator's topic directions, and the operator chooses them.

### Can the coordinator read our data from an update?

Partly, one has to assume. The texts stay with the client, but an update is made from them.
[Chen and others](https://arxiv.org/abs/2601.17533) (2026) rebuilt training texts almost completely from the gradients of
LoRA adapters, for BERT among others. Our clients send the change after a whole pass over their data, not single
gradients; how much can be read from that, we have not measured. Hiding the updates by encryption would also hide the
attackers from us; there are [protocols with two servers](https://arxiv.org/abs/2006.04747) that do both, and
we did not build one. So we tell participants: only take part with texts that the operator may see.

### What does a client have to provide?

Its adapter (a file of fixed shape), the number of texts, and a key. With the chain also a wallet with 100 test tokens.
Never a text. What it says about its texts is not checked.

## Questions about whether it is real

### Is this a simulation?

The published results are: one computer played all clients, one after the other. The training and the data are real, the
network between the clients is not. The live nodes are no simulation: separate programs train and send over the network.
One round with eight of them worked, 5 of 5 honest allowed and 3 of 3 poisoned left out, all on one computer. Two
computers have not been tried.

### Where is the TinyLlama run?

There is none. The code for it is complete and was tried on a tiny model of the same family. When the run exists it will be
imported from the computer with the GPU, and the console will mark it **Replay**, because it is a recording and not
live.

### How do I check one of your numbers?

Choose one. RESULTS names its manifest: the commit, the settings, the seeds, and the hash of every file. `make thesis`
draws every figure and table again from the runs; on 2026-12-27 all 172 figures came out byte for byte the same.
Training
again on another processor may give slightly other numbers; we have not tried that.

### What would you do next?

1. Measure Stage 2's thresholds (10 to 15 hours of this laptop). Then somebody can be blocked for the first time.
2. Five rounds in a row with and without the firewall, which answers the question of the 1%.
3. TinyLlama on a GPU, two computers, the public test network.
4. Research: attackers who act alone, reversed updates, how much an update gives away.

### Questions that only you can answer

Prepare these yourselves, each in your own words: who did which part; why you chose this topic; what was hardest; what you
would do differently. And: **which tools helped you?** The commits name an AI assistant as co-author. Say what it did, what you
decided and checked, and look up what your department wants to have declared.

## The demo in eight minutes

### The day before

```bash
.venv/bin/python -m delora_lab.replay e2_holdout/backdoor-r0.4-a0.5-s3 --policy 0.5.0   # for 3:45
DELORA_RUNS_PATH="$PWD/runs" DELORA_UID=$(id -u) make up WITH=chain
C="docker compose -f deploy/compose.yml --profile local --profile chain"
$C exec local-bridge delora-bridge rehearse        # one minute later the slash is on the page
```

The first line copies one recorded round, with the verdicts that policy 0.5.0 gave it in December, into a run of its own;
nothing is trained or judged again. The second shows the project's recorded runs in the console. After it, nothing
needs the internet. Go through the script once with the projector, in a window of at least 1280 pixels at 100%.
**Record that run**: it is the fallback for every step.

### Script

| Time | Page | Do | Say | If it fails, show |
|---|---|---|---|---|
| 0:00 | System | point at the three green lines: database, worker, runs folder | Everything runs on this laptop, also without the internet | [picture](../ui/screenshots/system.png) |
| 0:30 | Studio | open *Sybil ring 40%*, **Compare aggregators** | The same 20 clients, 8 of them attackers, through three usual methods and through ours. The updates are generated for speed, the firewall is the real one | [picture](../ui/screenshots/studio-comparison.png) |
| 1:15 | the comparison | point at the merged attackers | Without a firewall every malicious update was merged. With it, none | |
| 2:00 | Studio | the same scenario, **Start session**, **Run round** three times | The firewall is not told who attacks | [picture](../ui/screenshots/studio-session.png) |
| 3:00 | Attack monitor | the same run | Each column is a round. The eight attackers are marked, the honest ones are not | [picture](../ui/screenshots/attacks.png) |
| 3:45 | Attack monitor | choose the run `replay_policy_0.5.0`; scroll to **Suspected attack**; then open *client-02* on the page Clients | Now real training: 20 DistilBERT adapters from December. All eight attackers are in one ring; six are called *backdoor-like*, two *unknown*. That is a suspicion, not proof | [picture](../ui/screenshots/attacks-suspected.png) |
| 5:00 | Benchmarks | point at **Missed** and **Not measured** | We wrote the aims down first. At 20% attackers we missed ours | [picture](../ui/screenshots/benchmarks.png) |
| 6:00 | Chain and ledger | choose *4 clients slashed* in the list on the right; read one line from left to right | Four clients lost their stake. This is a rehearsal on a local chain, with generated updates. In a real round nobody can be blocked yet | [picture](../ui/screenshots/chain-ledger.png) |
| 7:15 | the [claims ledger](CLAIMS_LEDGER.md) | scroll through the status column | Every sentence of our report has a line here: measured, shown, designed or planned | the file itself |

When the TinyLlama run exists, import it the day before ([user guide, task 7](../ops/USER_GUIDE.md#7-bring-in-a-run-from-another-computer))
and show it at 3:45 instead. Say that it is a replay.

### If something breaks on the day

1. One step fails: show its picture, say that it is a picture, go on. Do not repair in front of the panel.
2. The console does not open: `make up WITH=chain` again (about half a minute), and talk through the first question
   meanwhile.
3. Nothing works: play the recording, and say that it is one.

### Rehearsals

| When | Who | From | Outcome |
|---|---|---|---|
| 2026-12-27 | technical check, not a rehearsal by the team: every step clicked by a program | clean `make up WITH=chain`, 6 min 50 s with the build of the images; then without internet | all steps worked, no page needed more than 4 s; three wrong sentences in this script were corrected (three green lines, not four; the suspected attacks need the replay command; on the chain page the round must be chosen) |
| | | | |

Still to do by both of us: two rehearsals from a clean `make up`, one led by each. **Not done yet.**

## Changelog

- 1.0.0 (2026-12-27): first version (P7-06).
