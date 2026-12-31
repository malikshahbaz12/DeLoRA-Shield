---
title: Load, and failures on purpose
status: living
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Load, and failures on purpose

How many people a server of DeLoRA-Shield stands, and what happens when something breaks (P6-08). Measured on
2026-12-31 at commit `4db8b21`; every figure is from [the record of that run](server_drill.json). How fast the
console itself is (size, first page, 3D) is in [ui/PERFORMANCE](../ui/PERFORMANCE.md).

| Question | Answer |
|---|---|
| How many can read at the same time? | 95% of the answers come within 117 ms with 10 readers, 244 ms with 50 readers, 722 ms with 100 readers. **The aim, 300 ms with 50 readers, is met** |
| And when all of them click in the same moment? | The last of all answers comes after 135 ms with 10 readers, 458 ms with 50 readers, 1.4 s with 100 readers |
| Are the answers right under load? | yes: no wrong answer in 16,131 requests, no live connection lost |
| Do open pages stay live? | yes: an event reaches 50 open pages within 312 ms (95%), also beside 100 readers |
| What if something breaks? | 8 kinds of failure were caused on purpose; all ended as expected |
| Does it grow over time? | no: 45 minutes of light use; the API and the worker then need no more than before ([below](#memory-over-time)) |
| How fast is the bridge? | about 7.1 rounds of 20 clients a minute on the local chain |

**All of it on one computer**, which ran the server, its database, the chain and the program that made the load, all at
once. A server of its own should be faster. Measure there before you promise anything.

## The computer

| | |
|---|---|
| Processor | Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz, 8 threads |
| Memory | 14.9 GB |
| Power | mains. On its battery a laptop is several times slower |
| System | Linux 7.0.0-56-generic, Docker 29.10.2 |
| Server | the set-up of [INSTALL](../../INSTALL.md) with HTTPS: Caddy, one API process, one worker, the bridge, PostgreSQL 16, a local chain with a block every second |

## Many people at once

`deploy/k6/load.js` does four things for 60 seconds, with k6 (a test tool, no part of the product):

- **readers** open one page of the console after the other and look at each for 1 to 3 seconds. They do not all begin
  in the same moment;
- **50 listeners** only keep the live connection open, as a page on a wall does;
- a **quick run** of 20 clients and two rounds starts every 5 seconds;
- somebody **signs in** every 10 seconds.

When that is over, all readers open the first page **together**, in the same millisecond, as open consoles do when a
server is back.

| 50 listeners and | 10 readers | 50 readers | 100 readers |
|---|---|---|---|
| An answer: median | 14 ms | 17 ms | 57 ms |
| **An answer: 95% within** (aim: 300 ms) | **117 ms**, met | **244 ms**, met | **722 ms**, missed |
| An answer: 99% within | 219 ms | 417 ms | 1,067 ms |
| An answer: slowest | 375 ms | 583 ms | 1,431 ms |
| All together, five questions each: the last answer after | 135 ms | 458 ms | 1.4 s |
| A sign-in: 95% within | 123 ms | 185 ms | 216 ms |
| A quick run from the click to its end: median | 1.4 s | 1.6 s | 2.0 s |
| A live event: 95% within (aim: 1 s) | 224 ms, met | 287 ms, met | 312 ms, met |
| Requests a second | 15 | 70 | 129 |
| Wrong answers | 0% of 1,083 | 0% of 5,260 | 0% of 9,788 |
| Live connections lost | 0 | 0 | 0 |
| Processor of the API, in the middle (100% is one thread) | 27% | 66% | 116% |
| Processor of the worker | 231% | 236% | 149% |

**How much these times vary.** On 2026-12-28 the same measurement gave 110 ms with 50 readers
([record](drills/2026-12-28-all-six.json)). To see whether the program had become slower, the program of that day and
the present one were measured in turn on 2026-12-31: the old one needed 207 and 303 ms, the present one 287 and 214 ms
([record](drills/2026-12-31-old-and-new.json)). So it is not the program: the laptop was slower that day, with other
containers and an editor running beside the test. On a busy laptop the time lies around the aim.

**What limits it.** The API is one process, and its threads stay on one core of the processor
([ADR-029](../architecture/adr/ADR-029-many-open-pages.md)); at 100 readers it used 116% of one. Several API
processes are not supported yet: the limit on sign-ins and the numbers of the live events live in the process
([THREAT_MODEL_CONSOLE](../security/THREAT_MODEL_CONSOLE.md#accepted-risks)). The worker and k6 took their share of the
same processor.

What was slow in earlier drills, their figures and records, and what was tried without effect are in ADR-029.

**The bridge.** The load made rounds faster than the bridge settles them: 30 rounds were settled during the
load, and the other 50 in the 425 seconds after it, 7.1 a minute. Every update needs two
transactions of its own (commit and reveal), and the bridge takes one round after the other. A round with real training
takes minutes (about 14 for 20 clients on the development laptop), so nothing waits there. If quick runs should not go on the chain,
set `DELORA_BRIDGE_AUTO_ATTACH=live` ([CONFIGURATION](CONFIGURATION.md#bridge-to-the-contracts-fr-11)).

## Memory over time

Light use for 45 minutes (2026-12-31, commit `cc8953f`, [record](endurance.json)): two people read whatever the API can
answer, three pages keep their live connection, a quick run of 20 clients starts every 45 seconds, and the bridge
settles its rounds. The highest memory of each container in each third of that time, in MB, and the most it may take
([CONFIGURATION](CONFIGURATION.md#containers)):

| Container | first third | second | last | limit |
|---|---:|---:|---:|---:|
| API | 357 | 367 | 372 | 3,072 |
| worker | 143 | 115 | 118 | 6,144 |
| bridge | 175 | 184 | 206 | 3,072 |
| PostgreSQL | 75 | 87 | 92 | 2,048 |
| web server (Caddy) | 27 | 29 | 28 | 512 |
| local chain | 246 | 388 | 520 | 2,048 |

**The API and the worker level off:** neither needs over 10% more in the last third than in the second. 16,720 answers were right, 0 wrong; 0 of 344 live connections were lost. No container was started again.

- **What still rises a little is no leak.** The API and the bridge keep the files of the rounds they have read, at most
  32,768 of them. The bridge went from 113 to 127 MB in 116 rounds that way. A trace of what each program
  holds showed nothing else that grows. The bridge's highest figures are its health check, a second Python every 30 seconds.
- **With a real model the worker needs more.** The same use for 46 minutes, the programs without containers, began with
  a live run on DistilBERT ([record](endurance_live.json)): the worker took 1,531 MB while it prepared the model, 693 MB at the end;
  the API took 511 MB at most. Real training of a quick run needs about 1.7 GB for itself
  ([RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md)).
- **The local chain grows with every round,** because Anvil keeps the whole chain in memory: about 4 MB for a round of
  20 clients, so its limit is reached after about 550 rounds. Its container then starts again from the chain's file, which takes about half
  of the memory, and the bridge sends the last seconds once more. When that no longer helps, begin
  [a new local chain](BRIDGE_RUNBOOK.md#5-the-chain-does-not-answer). A public network has no such limit.

## Failures on purpose

What should happen was written down before (`scripts/server_drill.py`).

| What was done | What should happen | What was seen | |
|---|---|---|---|
| The worker's program is killed in the middle of a Studio session of 20 rounds. | Docker starts it again. The session stops at its last finished round within about 30 s, keeps no half round, and Resume runs only what is missing. | paused after 30 s with 5 of 20 rounds; a worker was there again 0 s later; after Resume each of the 20 rounds is there once | as expected |
| The database is stopped for 8 s while somebody reads twenty times a second, then started again. | While it is away the API answers with an error at once and does not end. When it is back, answers come again without a restart, and nothing is lost. | answers while it was away: 122 times 503, the slowest after 0.1 s; `/readyz` 503, `database unreachable`; answers again 0.7 s after the start; the API was not restarted, all runs are there, a quick run works | as expected |
| The bridge is killed after the first commitments of a round, and started 5 s later; three generated rounds with four attackers. | It goes on where the chain is. Every step is on the chain once, all three rounds are settled, and the third ends in a slash of the four attackers. | killed with 10 of 10 commitments on the chain; 18 s after its start all three rounds were settled (clean, clean, slashed); 4 clients slashed; no event twice | as expected |
| Prometheus watches the server with the project's rules; only the minutes that a fault has to last are cut to 4 s. Then the faults: the worker stops while eleven sessions wait; three runs fail on a full disk; the database stops; the API stops; the chain stops; the bridge is killed with a round open; the hash of a sealed verdict table is changed in the database. | The healthy server raises no alert. Each fault raises its own alerts and no other, and they go out when it is repaired; only the one about failed jobs stays for its hour. | none on the healthy server; then NoWorker after 6 s, QueueBacklog after 6 s, JobsFail after 3 s, DiskNearlyFull after 4 s, ErrorRate after 6 s, DatabaseDown after 6 s, ApiDown after 6 s, ChainDown after 7 s, BridgeDown after 33 s, BridgeStuck after 8 s; each went out after the repair. The bridge stopped the changed round with “the verdicts of this round were changed after they were sealed”, and settled it once the right hash was back | as expected |
| The disk with the runs (160 MB here) is filled to 93% and then to the last byte; then the space is freed. | From 90% on, the figure behind the alert DeloraDiskNearlyFull is below its limit of 10%. On a full disk a new run fails and says why, and reading goes on. With space again, a new run works without a restart. | 7.0% free in the figure; on the full disk the run failed with “worker error: [Errno 28] No space left on device”; reading answered 200; after freeing the space a run succeeded | as expected |
| Five broken WebSocket frames, each on a connection of its own: unknown kind, not masked, a continuation of nothing, text that is not UTF-8, an announced length of 2^62 bytes. | The server closes that connection with a code of RFC 6455 (1002, 1007 or 1009). Other connections stay open and get the next event. | unknown kind: 1002, not masked: 1002, continuation of nothing: 1002, not UTF-8: 1007, 2^62 bytes: 1009; the connection beside them got the events of the next run | as expected |
| The API's program is killed. | Docker starts it again within seconds; whoever was signed in still is. | answers again after 4.7 s, with the session of before | as expected |
| Fifteen sign-ins with a wrong name from one address, one after the other. | The tenth is the last that is looked at; then 429 with the time to wait. Who is signed in already notices nothing. | 10 times 401, then 5 times 429 (Retry-After: 60 s); the open session went on | as expected |

**What the drill found while it was written**

- While the database was away the API answered 500, as if it were broken itself. It answers 503 `database-unreachable`
  now, with the time to try again.
- Whoever opened the list of quick runs stopped the whole server for that moment, because its route waited for the
  database in the thread that hands out all answers. It no longer does, and a test asks every route.
- The threads of the API got in each other's way: half of its time went into changing between them. ADR-029 says what
  changed.
- The attack monitor became slower with every round that was settled on the chain: it went through every event of the
  contracts since their deployment. It reads the events of its own run now, and a test counts them.
- Three runs failed on a full disk, and the alert about failed jobs stayed silent. Prometheus counts from the first
  number it sees, so the first failure was never counted as one. The API now shows 0 for every kind of job from the
  start, and the alert comes with the third failure.
- The check of the bridge failed twice: the bridge was still busy with rounds from before, first those of the load, then
  those of the check of the worker. It had lost nothing. The drill now waits until it has caught up.

## How to repeat it

```bash
make images
make drill OUT=docs/ops/server_drill.json     # about 20 minutes; keep the computer quiet, and a laptop plugged in
python scripts/drill_page.py                  # writes this page again from that record
make drill ONLY=database,alerts               # single checks
make endurance OUT=docs/ops/endurance.json    # memory over time: 45 minutes; the computer can be used meanwhile
```

Each starts a server of its own (compose project `delora-drill`, ports 18080 and 18443), with new secrets and a small disk,
and removes it at the end; so only one of them at a time. Another server on the same computer is not touched. How to run only the load against a
server of yours is written at the top of `deploy/k6/load.js`; it starts quick runs there.

## Not measured

A server of its own; more than 100 readers; days without a break (the longest run took 45 minutes); nodes that send their updates while others
read; real training beside the load.

## Changelog

- 1.1.0 (2026-12-31): measured again.
- 1.0.0 (2026-12-28): first version (P6-08).
