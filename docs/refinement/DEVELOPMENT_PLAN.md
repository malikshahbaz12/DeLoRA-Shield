---
title: Refinement development plan
status: accepted
owner: Waqar, Shahbaz
version: 1.5.2
last_updated: 2026-12-27
applies_to: v0.5.0-dev
---

# Refinement development plan

For the two team members and the supervisor. It says how the console and its features become more
accurate, more useful and better looking before the last training runs, in what order, and how each
step is proven.

It starts from the [feature inventory](FEATURE_INVENTORY.md) (what exists and what is missing) and
covers the refinement phases 1 to 6. The research, contract and bridge work packages stay in the
[implementation plan](../process/IMPLEMENTATION_PLAN.md); section 8 says how the two meet.

## 1. What does not change

- **Nothing that works is removed or renamed.** `tests/baseline/surface.json` lists 600 routes,
  endpoints, events, commands and keys; a test fails if one disappears.
- **The firewall is locked**: its maths, thresholds, policies, verdict meanings, the attack,
  partition, training and aggregation code, and every recorded result. The golden verdict test must
  stay byte-identical.
- **The firewall never sees ground truth.** Assigned roles and simulator labels stay in the
  evaluation and Studio code (ADR-006).
- **Every number comes from a run file through the API** (ADR-008). Nothing is typed into a page.
- **Held-out data is scored once.** A better-looking console never means better-looking numbers.

## 2. Design direction: a measuring instrument

DeLoRA-Shield measures every client against a threshold and records what it decided. The console should
look like the instrument that does this: scales with ticks, one threshold line, plain readings, and
colour only where the firewall gave a verdict. The look comes from the project's own data, so no
other project could use it unchanged.

### 2.1 The pieces that make it ours

| Piece | What it is | Where it appears |
|---|---|---|
| **The mark** | Five bars of a spectrum that form a shield; one bar is cut at the threshold line: the update that was taken out. Drawn in code, in ink. | Top bar, sign-in, browser tab, printed report |
| **Round trace** | One needle per client, as high as the score that decided its verdict, with the threshold drawn across. The needle's tip has the verdict's shape and colour. A whole round is read in one look. | Overview (the leading figure), Spectral, Studio timeline, run picker |
| **Score scale** | A ruler with ticks. A marker shows this client, a line shows the threshold, and faint ticks show every other client of the round. | Client drawer, audit record; a small version in table cells |
| **Readout strip** | One surface divided by hairlines instead of a row of separate cards. Numbers in ink; a verdict's colour stays on its icon. A bar below shows how the round divides. | Overview, Attack monitor, Benchmarks, System |
| **Phase track** | The seven phases on one line, each with its measured fact ("20 checked", "207 ms", "did not run"). | Overview, Spectral |

### 2.2 No generated look

The console must not look as if it came from a generator or a template, and nothing in it is
labelled or decorated as "AI". These are the usual signs and what we do instead.

| Sign | What we do | Checked by |
|---|---|---|
| A row of equal cards, each with an icon and a big coloured number | One readout strip, ink numbers, muted zeros | review |
| An icon next to every heading | Icons only for verdicts, states and controls | review |
| Cards inside cards | One surface per topic; hairlines inside it | `Panel` warns; review |
| Chart library defaults | Our own axes, ticks, threshold line, labels and tooltips | review |
| Gradients, glow, glass, purple | Flat token colours | `check-single-theme.ts` |
| Sparkle, robot, brain or wand icons; "AI-powered"; emoji | None | `check-single-theme.ts` (extended in Phase 1) |
| Stock pictures or generated images | Only drawings made in code from data | review |
| Welcome texts, slogans, "insights" | A sentence that says what the page answers | review |
| Invented sample data | Recorded runs only | `check-no-literals.ts`, fixtures recorded from the API |

### 2.3 Fixed values

The colours, type sizes, 4 px grid, radii, control heights and layout sizes are those of the
refinement guide and are listed in [DESIGN_TOKENS](../ui/DESIGN_TOKENS.md). The colours were replaced
once, on 2026-12-24 ([REDESIGN_PLAN](REDESIGN_PLAN.md)): amber and red were 11.0 apart where 15 is
needed, and the team wanted a look of its own. Creativity happens in
composition, drawing and interaction, not in new colours. Movement is 120 to 160 ms, only when
something opens, closes or changes place, and none when the reader's system asks for reduced
motion.

### 2.4 Technology

The project uses the technologies of the proposal; `tests/test_technologies.py` fails when a library
appears that neither the proposal nor a requirement names
([REQUIREMENTS](../requirements/REQUIREMENTS.md), section Technologies).

| Topic | State |
|---|---|
| React 18, TypeScript, Vite, Tailwind CSS, Three.js with React Three Fiber | In use |
| Python 3.11, PyTorch, transformers, peft, NumPy, SciPy, scikit-learn, safetensors | In use |
| Solidity, Foundry, OpenZeppelin | In use |
| Charts | Our own SVG components. Recharts was not in the proposal and is removed |
| Web3.py | Missing; comes with the bridge (P5-01). Until then the Chain page reads with viem, which then goes |
| Pinata IPFS | Missing; work package P5-16 |
| Colab T4 | Replaced by local runs and the university's lab PC, by the team's decision |

### 2.5 Live data

Every chart and number follows the run files by itself. The rules and the measured delays are in
[TELEMETRY_EVENTS](../architecture/TELEMETRY_EVENTS.md). Built in Phase 1 at the team's request,
although parts of it (following the newest round, Newest first in the audit log) were planned for
Phases 2 and 3.

It also holds with many viewers. In a load test with a round every 2 seconds, 10 pages show new
verdicts after 0.66 s and 50 pages after 1.7 s, and no page misses a round
([PERFORMANCE](../ui/PERFORMANCE.md)). With 50 pages, 95% of the answers arrive within 0.83 s on the
laptop; the release allows 300 ms. Phase 6 repeats the test on the release set-up and decides whether
the API needs a second process.

## 3. What "more accurate" means

Two different things improve accuracy, and only one of them can be done now.

**Accuracy of what the console says** can be finished before training. Each row names the evidence
and the test that will prove it.

| # | Today | Change | Proof | Phase |
|---|---|---|---|---|
| N-1 | Each page is tested alone. Nothing checks that two pages show the same number for the same thing. | A browser test reads the round's counts on Overview, Clients, Spectral, Attack monitor and Audit log and compares them with the API and with each other. | `consistency.spec.ts` | 3 |
| N-2 | Rates stand alone: "Attackers caught 87.5%". | A rate shows its count: "7 of 8". Recall, honest false positives, precision, gates and comparison tables. | Unit tests against recorded answers | 3 |
| N-3 | RESULTS.md gives 95% intervals; Benchmarks shows "66.7%" without its sample size. | `n` and the Wilson interval beside every rate the API can count. The statistics code exists (`delora_engine.evaluation.stats`). | API test with known answers; page test | 3 |
| N-4 | The audit log keeps every scoring of a run. In `e2_detection` all 180 client-rounds were scored more than once and 60 have a different verdict under policy 0.2.0 and 0.3.0. The page does not say which one is current. | Each record is marked "current" or "earlier scoring"; a switch shows the current scoring only. The log itself is not touched. | API test on that log; page test | 3 |
| N-5 | A client's score and the threshold are two numbers in different places. | The score scale draws both, with the distance to the threshold in words. | Unit test: position and distance equal the recorded values | 1 (component), 3 (all pages) |
| N-6 | A value's tooltip names the endpoint and the file. | It also names the policy version and the manifest hash, so a number can be traced to one exact run. | Unit test | 1 |
| N-7 | Clients and Audit log have no export (finding P-1). | CSV of exactly the rows, columns, order and filters on screen; the audit log also as JSONL, for all matching records. | A test parses the file and compares it with the table | 3 |
| N-8 | Texts written for the 40% submission: contracts "arrive in M5", "Slashing arrives in M5" (P-7); the reason in `gates.yaml` for "Not measured" (W-4). | Say what is true now: written and tested, not deployed. The gate's reason changes together with P2-07. | Page test; `make docs-check` | 3, 6 |
| N-9 | With fewer clients than `min_clients`, Stage 1 does not run and every valid update is allowed (L-2). Only the phase track says so. | A notice on Overview and in the Studio: "This round was only format-checked." It is also listed in LIMITATIONS. | Page test with a recorded small round | 3 |
| N-10 | `make demo` prints "rejected 0" although it rejected two files (P-8). | The summary counts files without a label separately. | Unit test | 6 |
| N-11 | The model head was trained on 1600 samples while the setting says 2000 (L-1). | The report and MODEL_CARD say 1600. The code stays: retraining would invalidate every comparison. | `test_experiment_clis.py` already pins it | 6 |
| N-12 | A run names its open-source model ("tinyllama"), not which version of it was downloaded. | Every new round records the exact Hugging Face commit of the model it started from. Runs made before keep "not recorded". | Unit test with a cached model; API test | 3 |
| N-13 | A federated round stores which clients were merged, but the API answers `included: null` for it. | The answer holds the number and the names, read from the run's own state file. | API test on a recorded federated run | 3 |

**Accuracy of the detection itself** needs runs, and it follows the pre-registered protocol. Today's
held-out recall is 66.7%, 87.5% and 94.4% at 20%, 40% and 60% attackers with no honest client
flagged. The work that can improve it is Stage 2 (P3-05), calibration for TinyLlama (P2-06) and the
five-seed protocol (P2-07). Thresholds are never tuned on held-out data and never changed to make a
page look better.

## 4. Feature by feature

What each feature gains. "Kept" means tests from Phase 0 still have to pass unchanged.

### 4.1 Overview: what happened in this round?

| Today | Refinement | Accepted when |
|---|---|---|
| Six separate cards; zeros in red and grey; baselines differ | Readout strip with a composition bar; each reading still opens the filtered client list | Values equal the recorded round (existing test) |
| The run id is shown three times; banner and stepper push the content down | One header line, a slim Simulated note, the phase track with measured facts | First table row visible at 1440x900 |
| The spectrum preview cuts off its last label | Round trace as the leading figure; the spectrum stays beside it, fixed | Screenshot review |
| Reasons as raw codes | A short sentence, the code on hover | Unit test for every known code |
| "New round available" notice | Kept | Existing test |

### 4.2 Spectral: why were clients flagged?

| Today | Refinement | Accepted when |
|---|---|---|
| Bars without direct labels | Share of the first eigenvalue labelled on its bar; threshold line labelled with value and method | Label equals the recorded ratio |
| "Decision statistic" as bars in verdict colours | Round trace, large, with names of the clients above the threshold | Every scored client is drawn; keyboard can reach each one |
| 3D and 2D views | A plot frame with ticks; selected client named; view buttons as one group. No auto-rotation, `frameloop="demand"` as today | Existing WebGL and fallback tests |
| Legend as its own panel | Legend inside the plot's panel | Screenshot review |
| Ground truth switch, off by default | Kept | Existing test |

### 4.3 Clients and the client drawer: what do we know about each node?

| Today | Refinement | Accepted when |
|---|---|---|
| Filters: verdict, stage, id | Also reason and flag; all stay in the address | Shared link restores the view |
| "Reason" runs past the panel edge (P-4) | Column widths that fit 1440 px; score cell with a small scale for the deciding score | No sideways scroll at 1440 px with default columns |
| No export (N-7) | CSV export of the visible view | File equals the table |
| Scores as a list of numbers | A score scale per score: this client, the threshold, all other clients | Marker positions equal the values |
| "Stage reached: stage1" | "Decided by Stage 1 (spectral)" | Unit test |
| History as a table | History as a row of marks with the table below | Marks equal the recorded history |

### 4.4 Attack monitor: what was attempted, and did the firewall see it?

| Today | Refinement | Accepted when |
|---|---|---|
| One round leaves most of the matrix empty | Column width follows the number of rounds; a trace per round above the matrix | Screenshot with 1, 4 and 20 rounds |
| Rates without counts | Counts beside rates (N-2) | Unit test |
| "First detection: round-000" in large mono type | Reading in the interface typeface; "in the attack's first round" | Unit test |
| Ground truth shown by default (D-1) | Team decision, section 7 | |

### 4.5 Simulation Studio

| Part | Refinement | Accepted when |
|---|---|---|
| Presets | A list with a small network drawing per preset (honest and malicious nodes as solid and dashed rings) instead of cards inside a panel | Drawing equals the preset's roster |
| Builder | Form spacing fixed; warnings for a malicious share above 60% and for a ring of one node checked again; roster table with the same quiet style | Existing I-30 flow under 60 s |
| Session | Controls as one instrument row; readings (round, state, time) beside them; scoreboard inside a panel with counts, rates and intervals; the timeline shows a small trace per round and moves the whole page to that round | I-31 flow: ring found in under 2 min |
| Comparison | Small multiples on one shared scale without inner cards; the firewall arm marked | Same roster and seed in every arm (existing check) |
| Run picker on Studio pages (P-2) | Shows the session's own run, or says "Studio session" | Browser test |
| Report | Same mark, type and scales in print; A4 page breaks checked | Print to PDF, checked by eye and by test |
| Speed | Measured again: a 20-node synthetic round | Under 3 s on the laptop |

### 4.6 Benchmarks, Audit log, Policy, Chain, Settings, administration

| Page | Refinement | Accepted when |
|---|---|---|
| Benchmarks | Gate table with a small scale: target line and measured mark; `n` and interval; direct labels on lines; no legend where the line can be named | Marks equal `gates.yaml` and the results |
| Audit log | Current and earlier scoring (N-4), policy filter, live tail switch, raw JSON of a record, CSV and JSONL export | Tests per item; 10,000 lines stay smooth |
| Policy | Parameters grouped by stage; "First used" fits (P-4); the comparison lists only what differs, with a switch for all | Diff equals `changedPaths` (existing test) |
| Chain and ledger | Diagram COMMIT, REVEAL, VERIFYING, FINALIZED drawn in code; status "Contracts written and tested, not deployed"; no numbers until the bridge exists | Page test; no figure without a chain read |
| Settings | Design reference with every component in every state, from the selected run | Approved by both members |
| Users, activity, System | Same table and readout style; System uses the shared spacing | Existing tests |
| Sign-in, not found, no access | The mark, one sentence, one action; the page header everywhere (P-3) | `auth.spec.ts`, router test |

### 4.7 From the open-source model to the new model

Asked for by the team on 2026-12-23: a reader must be able to follow the open-source model (DistilBERT
or TinyLlama) and the nodes that made each new model, live.

| Today | Refinement | Accepted when |
|---|---|---|
| The model, the clients that were merged and the merged adapter are in separate files and pages | One panel "How this model was made": the open-source model with its exact version, the adapter the round started from, the nodes that were merged and those that were left out with the reason, and the new adapter with its sha256 and, where measured, its accuracy and attack success | Every hash equals the file's; every node links to its record |
| A round started from the command line shows nothing until it is scored | The nodes of a round under way appear one by one as their updates are written, with the time each took. Never the simulator's attack notes, which are ground truth | A round written slowly to disk fills the page by itself (browser test) |
| All nodes run on one computer, one after another | A node on another computer can join a round: it signs in with its own key, trains DistilBERT or TinyLlama on its own data and sends only its update. The same firewall judges it, the same trimmed mean merges it, and the run is not marked Simulated because it is not | Two computers finish a round; a wrong key, a changed file, a second upload and another node's name are refused, each with a test |

DistilBERT and TinyLlama are files one downloads; they have no service that reports training. What
the console shows live comes from the nodes that train them.

### 4.8 Shared behaviour

| Feature | Refinement | Accepted when |
|---|---|---|
| Five states of every panel | Loading keeps the final layout; empty names the command; error says what happened, what to do next and the request id; not yet available names what is missing; simulated keeps its tag | Shown in the design reference; unit tests |
| Run picker | Searchable, grouped by experiment, with the verdict counts of each round | Find any run in under 5 s from the keyboard |
| Live updates | Reconnect after 1 s, doubling to 30 s; replay by `since_seq`; refetch on `resync` | Existing tests plus one that cuts the connection in the browser |
| Exports | One helper for CSV with correct quoting and UTF-8 | Unit tests with commas, quotes and line breaks |
| Keyboard | The whole demo path without a mouse | New browser test |

## 5. Phases and tasks

Each phase ends at a gate. The next phase starts only after the team approves it. S, M and L give
the size by the number of files touched.

### Phase 1: design system

| # | Task | Files | Size | Done when |
|---|---|---|---|---|
| T1.1 | The mark and name, as code | `src/design/brand/`, `public/favicon.svg` | S | Sharp at 16, 20 and 48 px |
| T1.2 | Controls: button states, disabled without fading, segmented control, input, select, switch, checkbox with 3:1 borders | `src/design/primitives/` | M | Contrast test covers control borders |
| T1.3 | Surfaces: panel, dialog, drawer, popover, tooltip, tabs, toasts, movement | `src/design/primitives/`, `tokens.css` | M | Reduced-motion test |
| T1.4 | Readout strip and stat tile | `components/shared/` | S | Existing Overview tests unchanged |
| T1.5 | Quiet table: header, sort mark, alignment, score cell | `DataTable.tsx`, `ScoreCell.tsx` | M | `table.test.tsx` unchanged; headers and cells share one baseline |
| T1.6 | Round trace and score scale | `components/charts/` | M | Drawn values equal the recorded round; keyboard and table view |
| T1.7 | Chart frame, axes, tooltip, threshold line in one style | `components/charts/`, `ChartFrame.tsx` | M | No chart uses library defaults |
| T1.8 | The five states and banners | `components/shared/` | S | Unit tests |
| T1.9 | Verdict badge, stage flags, phase track | `components/shared/`, `components/round/` | S | Colour, icon and word in every form |
| T1.10 | Provenance with policy and manifest (N-6) | `ProvenanceTooltip.tsx`, `provenance.ts` | S | Unit test |
| T1.11 | Old styling removed from every page: inner cards, own paddings, own table headers | `src/pages/`, `components/studio/` | M | Every page screenshot reviewed |
| T1.12 | Guard against a generated look | `check-single-theme.ts` | S | Its own tests |
| T1.13 | Design reference in Settings; DESIGN_TOKENS, POLISH_CHECKLIST, UI_GUIDE | `components/settings/`, `docs/ui/` | M | Approved by both members |

**Gate:** contrast test passes; design reference approved; no page shows the old styling; Phase 0
and golden tests pass; new pictures in `docs/refinement/phase-1/` beside `before/`.

### Phase 2: shell and navigation

| # | Task | Size | Done when |
|---|---|---|---|
| T2.1 | Top bar on the page grid: mark, run picker, state line, health, account | M | Nothing hidden without a way to open it at 1280 px |
| T2.2 | Searchable run picker with counts and traces | M | Section 4.8 |
| T2.3 | Studio pages name their own run (P-2) | S | Browser test |
| T2.4 | Navigation grouped by job: Round, Experiment, Evidence, Console. Same names, links and collapse memory | S | Every link in `surface.json` still opens |
| T2.5 | Page header: what the page answers, the run once, its facts from the API | S | Breadcrumb test |
| T2.6 | Not found, no access and page error with the header and a way back (P-3) | S | Router test |
| T2.7 | Demo path by keyboard; old links | M | Two new browser tests |
| T2.8 | Command palette: verdict marks for clients, counts for rounds, recent items | S | `command.test.tsx` unchanged plus new cases |

**Gate:** the demo path works from the keyboard; every old link works.

**Done on 2026-12-23.** `demo.spec.ts` goes from a recorded run to a ring that joins a running
network without a mouse; `links.spec.ts` opens 27 old links, and 26 of them pass on the console from
before the phase too (`/login` is new). What was found and fixed on the way is in the
[inventory](FEATURE_INVENTORY.md). Pictures: `docs/refinement/phase-2/`.

### Phase 3: pages

One task per page (T3.1 Overview, T3.2 Spectral, T3.3 Clients and drawer, T3.4 Attack monitor, T3.5
Benchmarks, T3.6 Audit log, T3.7 Policy, T3.8 Chain, T3.9 Settings and administration), with the
content of section 4, and T3.10 for the cross-page test (N-1). API additions: `current` and a policy
filter on audit records, audit export, counts and intervals on rates. Each addition updates the API
document, the generated types, the role table and `surface.json`.

T3.11 records and shows the exact version of the open-source model (N-12, N-13). T3.12 is the panel
"How this model was made" (section 4.7).

**Gate:** each page's Phase 0 tests pass; new pictures are reviewed beside the old ones.

**Built on 2026-12-23, gate open.** Every task is written. Tests ran up to and including
T3.8 (commit `f0d9788`). On that day the team decided to run all tests itself, so System, Users, User
activity, Settings (T3.9 in part) and the Model page (T3.12) wait for that. The cross-page test (T3.10,
`e2e/consistency.spec.ts`) passed when it was written. What was found and
fixed is in the [inventory](FEATURE_INVENTORY.md).

### Phase 4: features and Studio

| # | Task | Done when |
|---|---|---|
| T4.1 | Studio builder, presets, session, timeline, scoreboard, comparison and report (section 4.5) | Studio browser tests |
| T4.2 | Exports: one CSV helper, checked against the table for each page | File equals screen |
| T4.3 | Live updates under failure: connection cut, API restart, missed events | Browser test |
| T4.4 | Jobs survive a restart of the API and of the worker | Regression test for each |
| T4.5 | Time and memory: 20-node synthetic round, 60 clients in 3D, 10,000 audit lines | Measured and written in PERFORMANCE.md |
| T4.6 | A round under way, node by node (section 4.7), and the lab PC: set-up, training, watching it in the console and bringing the run home, rehearsed from a clean clone | Browser test; the rehearsal's log |
| T4.7 | Real nodes on other computers (section 4.7). A decision record and new rows in THREAT_MODEL come first | A round between two computers; refusal tests |

**Gate:** every inventory item works; a 20-node round takes under 3 s; an 8-node ring added at round
3 is flagged through the interface in under 2 minutes; role isolation, determinism and ratio
simulator tests pass.

**Built on 2026-12-24, gate open.** T4.1, T4.2, T4.6 (in the console) and T4.7 are written and pass the
compiler and the linters; T4.3 is written (`e2e/live.spec.ts`) and passed; T4.5 is measured
([PERFORMANCE](../ui/PERFORMANCE.md#large-rounds-and-long-logs)); T4.4 is covered by code and tests that were there before. The other tests of
this phase were run on 2026-12-27 and pass, and the way from training to the console was rehearsed on
the laptop with small runs. Left to the team: the lab PC itself (T4.6) and the round between two
computers (T4.7). Two rounds ran by hand on one computer, one with corrupted nodes and
one against the containers ([LIVE_NODES](../ops/LIVE_NODES.md)).

### Phase 5: production

Container images, compose profiles, `make up`, installation, upgrade and backup drills, scans and
alerts. These are work packages P6-02 to P6-06, P6-10 and P6-11 of the implementation plan; Docker
is already installed on the development machine.

**Gate:** a fresh Ubuntu machine goes from clone to a working console in under 10 minutes; scans
show no unhandled high finding; every route has a role test.

**Built on 2026-12-24, gate open.** Images, both set-ups, the two add-ons, INSTALL, alerts, scans, notices
and the release workflow exist. Both set-ups were started on the development laptop and passed the look
from outside; a backup was restored into an empty PostgreSQL, and the database went one version back and
forward ([drill](../ops/BACKUP.md#drill)). The scans have no unhandled high finding. Left to the team: the
time on a fresh Ubuntu machine (the CI job `containers` prints it; on the laptop the parts were in the
cache), an installation by an outside person (P6-09), one test of each alert, the choice of a licence.

### Phase 6: verification and release documents

User guide with pictures, admin guide, API reference, demo runbook, LIMITATIONS, third-party notices,
`RELEASE_VERIFICATION.md`; the demo by a teammate on a clean clone; first load, API and 3D speed
measured. N-10, N-11 and the README part of N-8 are done here.

**Gate:** a teammate completes the demo unaided. Merging to main and tagging stay with the team.

**Built on 2026-12-24, gate open.** User guide with pictures, [admin guide](../ops/ADMIN_GUIDE.md), generated
[API reference](../architecture/API_REFERENCE.md), [demo runbook](../process/DEMO_RUNBOOK.md),
[LIMITATIONS](../LIMITATIONS.md), notices, model card and
[RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md) are written; N-10, N-11 and N-8 are done, except the
reason of the unmeasured gate, which changes with P2-07. Left to the team: the full test run, the demo by a
teammate, the load test, the choice of a licence and the tag.

## 6. How each step is checked

| When | What runs |
|---|---|
| Every change | Lint, type check, unit tests, literal and style guards |
| Every phase | Full Python and console suites, golden verdicts, surface and API baselines, all browser tests with accessibility checks, visual baselines reviewed picture by picture, a clean clone |
| Phase 3 onward | The cross-page test (N-1) |
| Phase 6 | Load test, clean installation, demo runbook |

A failed check is reported as failed. A picture baseline is updated only after someone looked at the
new picture.

## 7. Decisions the team has to make

| # | Question | Suggestion | Needed for |
|---|---|---|---|
| Q-1 | Is the design reference approved? | Approved on 2026-12-23 | Phase 2 |
| Q-2 | Attack monitor: ground truth shown at first, or hidden at first as the guide says? | Shown: the page exists to compare with it, and it says so | T3.4 |
| Q-3 | May the report say the head was trained on 1600 samples? | Yes; it is what every run used | Phase 6 |
| Q-4 | Project licence | Team and university | Phase 6 |
| Q-5 | Is the Studio shown live at the defence or from a recording? | Live in fast preview, a recording as a fallback | Phase 6 |
| Q-6 | Who creates the free Pinata account for P5-16? | Either member; the key goes in the environment, never in the repository | P5-16 |
| Q-7 | What is the lab PC: Windows or Linux, which NVIDIA card with how much memory, may you install software, how much disk is free? | Linux, or Windows with WSL2, at least 15 GB free | T4.6, then the training |

## 8. After the refinement

| Work | Waits for | Where |
|---|---|---|
| Seven remaining seed-14 runs of P2-07 | The team's go-ahead; they are paused | Implementation plan P2-07 |
| Stage 2 fit and held-out evaluation, so that BLOCK can be issued | Development runs | P3-05 |
| TinyLlama: measurement, runs, calibration. Its policy 0.6.0 measures only and cannot quarantine anyone; a run with honest nodes only sets the thresholds | The university lab PC; the team trains there | P1-01, P1-11, P2-06 |
| Bridge, ledger and slashing events (FR-11) | The P3 gate and the supervisor's contract review (P4-01) | P5 |

The pages for these results exist or are planned above, so new results appear without new design
work: the round trace and score scale read any policy's deciding score, and the ledger table is
specified in the refinement guide.

## 9. Risks

| Risk | What we do |
|---|---|
| Restyling breaks a feature | Tests from Phase 0 are not edited to fit a new look; a text or role they rely on stays |
| The look drifts back to the ordinary | Section 2.2 is part of every review; the guard runs in CI |
| Fine lines and small ticks vanish on a projector | Checked at 1280x720 and from a distance; text is never below 12 px |
| More drawing makes pages slow | Drawings are plain SVG; first load stays under the 300 kB budget that CI checks |
| Phase 5 meets the bridge late | Compose keeps a separate `chain` profile, so the console can ship without it |
| Time runs short | Drop the palette additions first, then report styling. Never drop section 3 or Phase 6 |

## Changelog

- 1.5.2 (2026-12-27): the tests of Phase 4 were run; what is left of it to the team.
- 1.5.1 (2026-12-24): section 2.3: the colours were replaced once.
- 1.5.0 (2026-12-24): Phases 5 and 6 built; what is left to the team.
- 1.4.0 (2026-12-24): Phases 3 and 4 built; the team runs the tests itself, so their gates are open.
- 1.3.0 (2026-12-23): Phase 2 done; the open-source model's version, "How this model was made", rounds under way and
  nodes on other computers (N-12, N-13, T3.11, T3.12, T4.6, T4.7), asked for by the team; Q-1 answered, Q-7 new.
- 1.2.0 (2026-12-23): live data measured with 10 and 50 pages.
- 1.1.0 (2026-12-23): technology and live data; "threshold" instead of "limit"; Q-6.
- 1.0.0 (2026-12-22): first version.
