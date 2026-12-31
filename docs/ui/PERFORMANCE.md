---
title: Console performance
status: living
owner: Shahbaz
version: 1.9.0
last_updated: 2026-12-31
applies_to: v0.5.0
---

# Console performance

Budgets for the operations console and what was measured against them. The measurements come
from `delora-dashboard/e2e/perf.spec.ts`, which runs against the production build (`vite
preview`) and the real API, and writes `delora-dashboard/perf-results/perf.json`.

```bash
cd delora-dashboard
npx playwright test perf.spec.ts --no-deps   # starts or reuses the API on :8000 and preview on :4173
cat perf-results/perf.json
```

In the whole suite these tests are the `performance` project, which runs after all others: a time
measured beside other tests says more about the laptop than about the console.

## Budgets and measurements

Measured on 2026-12-31 (12:37 UTC run) on the development laptop (Intel i5-8250U, 4 cores),
headless Chromium from Playwright 1.66.

| Budget | Target | Measured | Status |
|---|---|---|---|
| JavaScript loaded by the first route (`/`), gzip | under 300 kB | 238,294 B in 32 files | Pass |
| Overview: stat tiles show live numbers after navigation start (median of 5 loads) | under 1 s | 311 ms (samples 471, 307, 311, 310, 316 ms) | Pass |
| 3D cluster view at 60 clients: frame time while orbiting (120 frames) | reported, no target | median 18.4 ms, p95 22.0 ms | Measured |

### 3D cluster view at 60 clients

This test opens the 60-client E-5 round (`e5_scaling--none-n60-a0_5-s0`, from `make scaling`)
and skips without it. It orbits the camera with the keyboard for 120 frames and records the time
between frames.

The renderer in this run was SwiftShader ("ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device
(Subzero)), SwiftShader driver)"): WebGL in software, on the CPU. A browser on a GPU should be
faster; that has not been measured. A median of 18.4 ms is about 54 frames per second.

Times vary with what else the laptop does. On 2026-12-11 (v0.5.0 features) the first route was
176,078 B and the median load 249 ms; accounts, the command palette and the Studio came after that.
After the refinement's Phase 1 it was 208,741 B and 343 ms. Phase 2 added 8 kB: the run picker, the
status panel and the richer palette. On 2026-12-23, before the new theme, the chain pages and the quality pass, it was
217,169 B, 278 ms and 16.6 ms a frame.

## Many people watching one run

`make watch-load` starts an API over a temporary runs folder with 200 finished runs, opens a number
of pages on one more run and finishes a round of 20 clients every 2 seconds. A page asks for what
Overview asks for, by the console's own rules. Pages and API share the laptop.

Measured on 2026-12-23; "now" is the middle one of three runs, "before" is one run on the previous
commit with the console's previous rule (a new event interrupted the request under way).

| 10 rounds, one every 2 s | 10 pages before | 10 pages now | 50 pages before | 50 pages now |
|---|---|---|---|---|
| An answer, median | 733 ms | 82 ms | no round answered | 634 ms |
| An answer, 95% within | 3087 ms | 329 ms | no round answered | 825 ms |
| Verdicts on a page after the round was written, median | 3.8 s | 0.66 s | never | 1.7 s |
| Rounds a page never showed | 30 of 100 | 0 of 100 | 500 of 500 | 0 of 500 |

Measured again with 50 pages, 10 rounds, one every 2 s: on 2026-12-27 without and with shared answers
(`delora_api/hot.py`), and on 2026-12-28 after [ADR-029](../architecture/adr/ADR-029-many-open-pages.md), the middle one of
three runs:

| 50 pages | Before | Shared answers | ADR-029 as well |
|---|---|---|---|
| An answer, median | 671 ms | 87 ms | 78 ms |
| An answer, 95% within | 980 ms | 360 ms | 342 ms |
| An answer, slowest | 1571 ms | 657 ms | 634 ms |
| Verdicts on a page after the round was written, median | 1.8 s | 0.8 s | 0.7 s |
| Errors, and rounds a page never showed | 0 | 0 | 0 |

The three runs gave 336, 342 and 396 ms for the 95% mark. **This case still misses the aim of 300 ms.** All 50 pages
follow the same run, so a new round makes them ask about 250 questions in the same moment, and the last ones wait for
the others. If each page waited a random moment first, the figure would be smaller and the verdicts would come later, so
that was left out. People who read different pages got 95% of the answers within 110 and 244 ms on two days
([a server under load](../ops/PERFORMANCE.md)). In a run of 8 rounds that was split by question, the slowest answers belonged to the
moment in which all 50 pages open at once. A round every 2 seconds is far faster than real training, where a round
takes minutes, and pages and API share one laptop here. Measure again on the server that will be used.

What made the difference:

- The console leaves a request under way alone and asks once more after the answer.
- The API works out the run list, the results, the run mode and a round's ground truth once per scan
  of the runs folder, for all pages that ask (`RunIndex.shared`).
- Policy and gate files are read once per change of the file.
- Events are sent uncompressed: they are a few hundred bytes each. An event is written out once for all pages.
- Pages that ask the same thing get the same bytes until the runs folder changes: the run list, the results, a
  round with its clients and its 3D view, and a page of the audit log. Every request is still checked for its
  session, counted and logged.
- The attack monitor is worked out once for all pages. The stake, and the roles of a session, come from the
  database and are looked up for each request.

Processor time of the API for one request (the mean of 40, two runs, 2026-12-27; a session of six rounds among 271
runs; the laptop was also training). These are the requests of the four pages that the
[load test of the server](../ops/PERFORMANCE.md) opens:

| Request | Before | Now |
|---|---|---|
| 3D view of a round | 12 ms | 0.3 ms |
| Audit log, 100 lines | 8 ms | 0.4 ms |
| Attack monitor | 24 ms | 7 ms |
| Policies | 8 ms | 6 ms |
| All 13 requests of the four pages | 67 ms | 27 ms |

Most of what is left is the web framework's own work, 3 to 4 ms for a request that no other page has asked.

One request on the project's own runs (207 to 239 runs, about 600 rounds), median of 9:

| Request | Before | Now | Now, first one after a change |
|---|---|---|---|
| Run list | 60 ms | 3 ms | 40 ms |
| Results | 27 ms | 3 ms | 16 ms |
| Policies | 61 ms | 5 ms | 30 ms |
| System | 20 ms | 3 ms | 20 ms |
| Ground truth of a round | 19 ms | 3 ms | 25 ms |
| Clients of a round | 4 ms | 4 ms | 12 ms |

The run list as the runs folder grows, first one after a change (generated rounds of 20 clients):

| Rounds in the folder | Before | Now |
|---|---|---|
| 600 | 20 ms | 20 ms |
| 1,800 | 61 ms | 63 ms |
| 2,400 | 362 ms | 84 ms |
| 6,000 | 924 ms | 208 ms |

The memory of files already read had room for about 2,000 rounds; with more, every list read every
file again. It now has room for about 16,000 and keeps one version of each file, so an audit log that
grows for hours does not fill it.

## Large rounds and long logs

Measured on 2026-12-24 on the same laptop, with a scratch copy of the runs.

| What | Aim | Measured |
|---|---|---|
| A simulated round of 20 nodes in the Studio (fast preview, ten rounds in a row) | under 3 s | 0.07 s |
| 60 clients in the 3D view | smooth | 18.4 ms a frame, see above |
| Audit log with 10,000 records (500 rounds, 8 MB): one page of 100, any filter, median of 9 | under 300 ms | 10 to 13 ms |
| The same log as a file: CSV, JSON lines | | 181 ms, 39 ms |
| Audit page on that log: first records on screen, median of 5 | under 1 s | 435 ms |
| Scrolling it, 120 frames | smooth | 16.7 ms a frame, 95% within 17.0 ms |
| Memory of that page | | 26 MB of JavaScript objects, 51 table rows in the page |

A round with **real** training is another matter: about 13 s for each node on this laptop, one after the
other, and two to three minutes to judge the first round, because the firewall first trains its own references.

## What keeps the first route small

- Every route is its own lazy chunk (`src/app/router.tsx`); the first route loads only the shell
  and Overview.
- Every chart is our own SVG (`src/components/charts/`); no chart library is installed.
- The form checking library (zod) loads with the Studio. The command palette takes the quick run's
  defaults from `labDefaults.ts`, which saves 26 kB on every first load.
- The 3D view (three.js, React Three Fiber, drei; about 238 kB gzip) is a separate lazy chunk,
  loaded only when the Spectral page shows the 3D view and WebGL is available.
- viem is bundled only with the Chain page.

## How the 3D view stays cheap

- One instanced mesh per verdict, not one mesh per client.
- `frameloop="demand"`: a frame is drawn only when the camera moves or data changes.
- Ground-truth rings face the camera only while it moves.

## What libraries write into the browser's log

The console writes nothing there itself; a browser test fails for every message that is not in this list.

| Message | From | Why it stays |
|---|---|---|
| `THREE.Clock: This module has been deprecated. Please use THREE.Timer instead.` | `@react-three/fiber` 8.18.0 with `three` 0.187.0, when the 3D view opens | written inside the library; nothing breaks. Version 9 needs React 19 |
| `THREE.WebGLRenderer: Context Lost.` | `three` 0.187.0, when the 3D view closes | `@react-three/fiber` gives the graphics memory back at that moment, which is right; the library reports it |
| `THREE.WebGLRenderer: WEBGL_lose_context extension not supported.` | the same, when it closes a view that the browser had stopped already (a driver reset) | nothing is left to give back. Only the test of that case allows it |
| `GL Driver Message (OpenGL, Performance, …): GPU stall due to ReadPixels` | the graphics driver of the browser under test | it appears when a test takes a picture of the 3D view |

`KNOWN_WARNINGS` in `e2e/helpers.ts` holds the others. A test fails when the version of the library changes, so that
somebody looks whether the message is gone.

## Changelog

- 1.9.0 (2026-12-31): the budgets measured again after the quality pass (Q-19).
- 1.8.0 (2026-12-30): what libraries write into the browser's log (Q-16).
- 1.7.0 (2026-12-28): 50 pages on one run after ADR-029.
- 1.6.0 (2026-12-27): the 3D view, the audit log and the attack monitor are shared too; cost of one request.
- 1.5.0 (2026-12-27): 50 viewers measured again, with shared answers.
- 1.4.0 (2026-12-24): a round of 20 nodes, an audit log of 10,000 records (refinement T4.5).
- 1.3.0 (2026-12-23): measured again after the refinement's Phase 2.
- 1.2.0 (2026-12-23): many people watching one run, before and after; cost of one request; the run
  list with thousands of rounds.
- 1.1.0 (2026-12-23): measured again after the refinement's Phase 1; own SVG charts instead of Recharts; the
  timing tests run after all others.
- 1.0.0 (2026-12-11): budgets, first measurements (I-24).
