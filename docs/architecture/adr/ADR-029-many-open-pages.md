---
title: "ADR-029: Many open pages, one process"
status: accepted
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-28
applies_to: v1.0.0-rc.1
---

# ADR-029: Many open pages, one process

**Status:** Accepted (2026-12-28; P6-08; decisions 5 and 6 added the same day). Adds to ADR-013 and ADR-016. No route,
answer or permission changes.

## Context

The aim of the project is that 95% of the answers come within 300 ms while 50 people read. The complete drill of
2026-12-27 missed it even with 10 people (356 ms), and with 100 it took 2.5 seconds. Cheaper answers had not helped. A
profile and a series of comparisons showed why:

- Python runs one thread at a time. Every request changed threads several times, first of all to ask the database whose
  session it carries. The threads sat on different processor cores, and each change had to wake another core. Tied to
  one core, the same program needed half the processor time and answered more questions.
- The routes of the quick runs and prompts read the database and log files in the event loop, the one thread that hands
  out all answers and events. Meanwhile the whole server stood still.

- Some questions went through the whole history of the network. The attack monitor of one run read every event of the
  contracts since their deployment, so it became slower with every round that was settled.

The first is a known trait of Python: [David Beazley](https://speakerdeck.com/dabeaz/understanding-the-python-gil)
measured 15.4 s for a program with threads on four cores and 7.8 s on one, and
[CPython issue 7946](https://www.python.org/pipermail/new-bugs-announce/2010-February/006827.html) is about the same
lock and threads that wait for a network.

## Decision

1. **Requests that wait at the same moment share one question about their sessions** (`auth/together.py`). Nobody gets
   the answer to a question that was asked before they came; they wait for the next one. So nothing is remembered, and
   signing out, losing a role or being disabled counts for the very next request, as before.
2. **The threads of the served API stay on one core** (`cores.py`), the one the system has chosen for it at the start.
   Native code with threads of its own, which is the password check, may use all of them. Linux only;
   `DELORA_API_ONE_CORE=0` turns it off.
3. **Nothing in the event loop waits for the database or a disk.** `test_event_loop_free.py` asks every route and fails
   when one does.
4. **A question that changes nothing is asked without a transaction** (`Database.reading`): one message to the database
   in place of three.
5. **A question about one run reads that run's history, not the network's.** The attack monitor, the details of a round
   and the polls of live nodes with own wallets let the database pick the rows (`settlement.py`, `live/wallets.py`).
   A finished quick run stays in the list as it was put together once (`lab/manager.py`).
   `test_long_histories.py` counts what is gone through.
6. **The look for new files takes at most a fifth of the core** (`events/tailer.py`). It comes every second and costs
   more with every round there is, 29 ms for 741 rounds. After one that took longer than a quarter of a second it rests
   four times as long as it took.

## What was measured

**Decisions 1 to 4.** The same computer, load and minute for each comparison: 50 readers and 50 live pages for 30 s, a
quick run every 5 s, PostgreSQL. The laptop ran on its battery, at a third of its speed, so the times are only good for
comparing.

| Tried | half of the answers within | 95% within | processor time |
|---|---|---|---|
| as it was | 862 ms | 2298 ms | 119% of a core |
| one question for all who wait | 184 to 231 ms | 812 to 1161 ms | 87 to 95% |
| **the same, and one core** | **44 to 50 ms** | **346 to 368 ms** | **54%** |

With 100 readers the last step brought 95% of the answers from 3155 to 550 ms, and 4979 answers in place of 3029.

**The complete drill**, on mains power: HTTPS, containers, the chain and the bridge. 95% of the answers came within

| | 10 readers | 50 | 100 |
|---|---|---|---|
| before ([record](../../ops/drills/2026-12-27-before-adr-029.json)) | 356 ms | 792 ms | 2474 ms |
| with decisions 1 to 4 ([record](../../ops/drills/2026-12-28-decisions-1-to-4.json)) | 83 ms | 301 ms | 2209 ms |
| with all six ([record](../../ops/drills/2026-12-28-all-six.json)) | 56 ms | 110 ms | 341 ms |

All readers began in the same moment in the first one, which makes it look somewhat worse than it was. In the second,
the gain with 100 readers had not carried over: the comparison above has no bridge. In the drill every quick run is
settled on the chain, and a quarter of the API's time went into the attack monitor's walk through all events.

**Decision 5.** Processor time of one answer, on a copy of the database of that drill (27 runs, 54 settled rounds):

| Question | before | after |
|---|---|---|
| attack monitor of a run | 27.5 ms | 5.7 ms |
| slashes of all runs | 22.1 ms | 13.1 ms |
| list of the quick runs | 7.0 ms | 5.6 ms |
| 13 questions of the console, one of each | 91.4 ms | 55.1 ms |

All 111 answers that were compared, among them the attack monitor and the slashes of every run and the details of every
round, are the same byte for byte.

Without effect, and therefore not built: fewer worker threads (4 or 8 in place of 40), another time slice between
threads (0.5 or 20 ms), and events read less often (every 0.25 or 0.5 s).

## What this does not solve

- **It is still one process on one core.** More readers than that core can serve need several processes, and those would
  have to share the events, the limits on sign-ins and the shared answers.
- **A program that is itself tied to the same core** gets in its way. The system moves all others to a free core.
- **On a processor with fast and slow cores** the API stays on the one it was on when it started.
- **The look for new files goes through every round there has ever been.** From about 6000 rounds on, live events come
  later than after a second. A run whose folder is moved into one that begins with `_` is not looked at any more, and
  not shown.

## Alternatives

- **Several API processes behind the web server.** The way to serve hundreds of readers; see above for what it needs.
- **Remembering a session for a second or two.** Simple and fast, but somebody who has signed out, or was disabled,
  would still be let in for that long.
- **An asynchronous database driver.** Fewer changes of thread, at the price of writing the whole read side twice: the
  same code serves the command line and the worker, which have no event loop.
- **Fixing the core in the container** (`cpuset`). It would hold for the password check too, which needs more than one,
  and not for an API started without containers.

## Changelog

- 1.1.0 (2026-12-28): decisions 5 and 6, after the complete drill; the figures on mains power.
- 1.0.0 (2026-12-28): first version.
