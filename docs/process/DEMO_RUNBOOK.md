---
title: Demo runbook
status: living
owner: Shahbaz
version: 2.1.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Demo runbook

A walk-through of DeLoRA-Shield in 15 minutes for a review or the defence. It uses two kinds of rounds: real
training runs that were recorded, and rounds that you start while people watch. Every number on screen comes
from a run; nothing is filled in by hand. For the defence itself there is a shorter script of 8 minutes, with the hard
questions, in the [viva pack](VIVA_PACK.md).

## The day before (about 30 minutes)

1. Install: `make setup` and `make dashboard-install` ([ENVIRONMENT](ENVIRONMENT.md)), or the containers with
   `make up` ([INSTALL](../../INSTALL.md)). This page uses the first way, because it shows the recorded runs in
   `runs/`. With containers, start them with `DELORA_RUNS_PATH="$PWD/runs" DELORA_UID=$(id -u) make up`.
2. Run `make demo` once. It trains 10 clients (about 8 minutes on an i5-8250U once DistilBERT and AG News are
   downloaded) and writes the run `demo_40`.
3. For the last part, run the round with
   [corrupted nodes](../ops/LIVE_NODES.md#add-corrupted-nodes) once; the script shows its result. Then make four
   nodes ready as [LIVE_NODES](../ops/LIVE_NODES.md#try-it-on-one-computer) says. Note how long your computer
   needs per node.
4. For the last minute, start `make chain` and `make bridge` in two terminals and run `make rehearse` once
   ([runbook of the bridge](../ops/BRIDGE_RUNBOOK.md#2-start-stop-and-restart)). They need Foundry; with containers it is
   `make up WITH=chain`. The rehearsed slash is then ready on the page.
5. Go through the script below once, on the computer and the projector that you will use. Set the browser to a
   window of at least 1280 px and 100% zoom.
6. Make a recording of the rehearsal. If something fails on the day, show the recording and say that it is one.

## Start

```bash
DELORA_LAB_ENABLED=1 DELORA_LIVE_ENABLED=1 make dev
```

Open <http://127.0.0.1:5173>. The top bar says **Live**, with a green dot for the API and the worker.

## Script

Lead with the question, not with the program: *Many people train one model together. Nobody sees the others'
data. How do we notice that some of them are poisoning it?*

| Minute | Page | Do | Say |
|---|---|---|---|
| 0 to 2 | Model | Open the run `e2_holdout`, 40% attackers, seed 3 | Each strand is one participant. All start from the same open-source model, train on their own data and send only the change. The firewall stands before the new model. Eight strands end there |
| 2 to 4 | Overview | Point at the score chart | Every participant gets one score: how similar its change is to the others' after ordinary differences in data are removed. Eight are too similar to each other: that is the mark of a coordinated group |
| 4 to 6 | Clients | Open a client in quarantine | Why it was stopped, in words, with the score among all others. The threshold was set on honest rounds before this round existed |
| 6 to 7 | Attack monitor | Same run | Because this is an experiment, we know who the attackers were. The firewall did not. Here: 8 of 8 caught, no honest one stopped. Then open the run with 20% attackers, seed 5: 0 of 4 caught. Small groups are its weak side, and we show it |
| 7 to 10 | Studio | Open a preset with a ring of 40%, fast preview, **Start session**, **Run round** three times. Add a ring of attackers while it runs, then **Run to end** | Now you choose who attacks. The firewall is not told. It is a fast preview: the updates are generated, the firewall is the real one |
| 10 to 11 | Studio | Open the comparison | The same participants through three common methods without a firewall, and through ours |
| 11 to 13 | Live nodes | The run you prepared: start the four nodes, or show them arriving. Then the finished run with corrupted nodes: **Last verdict**, and **How the model was made** | This is no simulation: four programs train and send their updates over the network. With other computers it is the same command with another address |
| 13 to 14 | Benchmarks | Point at **Missed** and **Not measured** | Targets were written down before the measurement. One was missed: at 20% attackers we catch 66.7%, not 80%. One is not measured yet |
| 14 to 15 | Audit log, Chain and ledger | Open one record; then the run *Chain rehearsal*: read one line of its last round from left to right | Every verdict is recorded with the policy that decided it. Here four attackers lost their stake: half was burned, half went to the honest ones. It is a rehearsal on a local chain with generated updates. In a real round nobody can be blocked yet |

## Say it exactly like this

Take the numbers from the page on the day. As of 2026-12-27:

| Statement | Number |
|---|---|
| Without a firewall the backdoor works | attack success 99.8% with plain averaging at 40% attackers, after three rounds with 10 participants |
| The firewall catches the ring | 66.7% at 20%, 87.5% at 40%, 94.4% at 60% attackers, on rounds that were scored once |
| It leaves honest participants alone | 0 of 300 stopped in rounds without an attack (95% interval up to 1.3%) |
| It is fast | under 1 second for 20 participants on a laptop; the aim was 2 seconds |
| What it does not catch | noise and reversed updates with the active policy; see [LIMITATIONS](../LIMITATIONS.md) |

Do not say: "it blocks attackers" (nobody is blocked before Stage 2 has its thresholds; it puts them in
quarantine), "attack success is below 1%" (not measured), "it works with TinyLlama" (not trained yet), "attackers lose
their stake" without "in a rehearsal, on a local chain", "your data are private" (an update can give something away),
"audited", "certified". The whole list is in the [claims ledger](CLAIMS_LEDGER.md).

## Questions that will come

| Question | Answer |
|---|---|
| Can an honest person be stopped? | Yes. Nobody was in our honest rounds, but data that is very unusual can look like an attack. That is why the first verdict is quarantine: no money is lost and the next round is a new chance |
| Why not look at accuracy? | A backdoored model still answers 85.6% of normal texts right. The damage shows only with the trigger |
| Why not Krum? | It is as good on a backdoor at 40%, but it needs to be told the number of attackers, and at 20% it threw out a quarter of the honest ones |
| What if the attackers know your rule? | We wrote that attacker (ADR-022). The measurement is still to come, and we expect it to cost something |
| Who watches the firewall? | The operator is trusted, and on the chain an arbiter can cancel a false report. [LIMITATIONS](../LIMITATIONS.md) says so openly |
| Is this a simulation? | The recorded runs are: one computer played all participants, with real training. The live nodes are not |

## If something goes wrong

| What you see | What to do |
|---|---|
| The top bar says **Offline** | start the API: `make api` (or `DELORA_LAB_ENABLED=1 make api`) |
| **No worker** | `make worker` (`make dev` starts it with the API); waiting runs then start |
| The Studio is disabled | start again with `DELORA_LAB_ENABLED=1` |
| A quick run shows **Interrupted** | its worker stopped; press **Retry** |
| "A lab run is already in progress" | wait for it, or cancel it in the Run panel |
| The 3D view is unavailable | the browser has no WebGL; the 2D view shows the same data |
| A node says that its key is refused | the key belongs to another run, or was withdrawn: add the node again |
| Port 5173 or 8000 is in use | `make dev` uses a running API; stop the other console |
| Nothing helps | show the recording and say that it is one |

## After it

Write down which questions came and what failed, and correct this page. The walk-through counts as tried when
a teammate has done it alone from a fresh clone: **not done yet**.

## Changelog

- 2.1.0 (2026-12-27): the last minute shows a rehearsed slash (the bridge exists since 2026-12-24); the short script for
  the defence is in the viva pack.
- 2.0.0 (2026-12-24): new script for the refined console: Model, Attack monitor, Studio comparison, live nodes;
  exact statements and questions; the numbers of the held-out runs.
- 1.2.0 (2026-12-17): real Detection Lab run (the default) started before minute 0, timing measured; synthetic is only a labelled fast preview.
- 1.1.0 (2026-12-11): `make dev` also starts the job worker; no-worker and interrupted fixes (I-27).
- 1.0.0 (2026-12-11): first version (I-24).
