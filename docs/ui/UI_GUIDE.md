---
title: Console user guide
status: living
owner: Shahbaz
version: 1.15.0
last_updated: 2026-12-23
applies_to: v1.0.0-rc.1
---

# Console user guide

The console answers four questions about a federated round: what happened, why each update was
flagged, how the firewall performs against its targets, and what was recorded. It cannot change a
verdict, a policy or a recorded run. The Studio is the one place that writes: it builds simulated
networks and runs them through the real firewall as new runs labelled Simulated.

Start it with `make dev` and open http://127.0.0.1:5173.

## Signing in and roles

In **local mode** (the default, `make dev`) there is no sign-in: the console runs as one local
Admin and the top bar says **Local mode** (its laptop icon alone when the window is narrow). The
API only listens on 127.0.0.1 in this mode.

In **server mode** the console opens on a sign-in page. After 12 hours without use you are signed
out and see "Your session ended. Sign in again to continue."; sign in again to continue where you were. Ten wrong passwords in
a row lock the account for 15 minutes; an Admin can unlock it sooner. The **Account** menu at the
right of the top bar shows your name and role, and has **Change password** (12 or more
characters, not your username, not a password known from data breaches; changing it signs out
your other browsers) and **Sign out**.

What you can do depends on your role; each role adds to the one before:

| Role | Can |
|---|---|
| Viewer | read every page except Policy and the admin pages |
| Analyst | also export scenarios and sessions, open session reports, save table views |
| Operator | also start quick runs, build scenarios, run Studio sessions and comparisons |
| Admin | also manage users, read the user activity log and the Policy page |

Buttons you cannot use are hidden, the command palette lists only what your role can do, and a
page outside your role says "not available to your role". The API checks every request, so a
hidden button is a convenience, not the protection.

## Everywhere

- **The run on screen.** The control at the left of the top bar says in words which run you look at
  ("e2_detection, Backdoor 40%, α 0.5, seed 0") and in which round. The arrows step to the previous
  or next round. On a Studio session, scenario or comparison it shows that page's own run.
- **Choosing a run.** Select the control or press **r**. Three columns read from left to right: the
  experiments, the runs of one experiment with their settings side by side, and the rounds of one
  run with a small trace of how each went. Type to search every run by what it is: "backdoor 40
  seed 3", an experiment, a day, the name of a Studio session or an id. Up and Down move, Left and
  Right change the column, Enter opens.
- **Top bar.** After the run: how its updates were made (**Trained**: real LoRA training, whether by
  the simulator or not; **Synthetic**: generated vectors, a fast preview; **Lab**: a Quick run with
  real LoRA training), with the neutral **Simulated** tag for a simulated run and **Replay** for an
  imported one; the active policy (links to Policy); the chain (links to Chain); **API** and
  **Worker**, which say whether both are ready ("API not ready", "Worker offline", "API unreachable"
  otherwise; no Worker when the deployment needs none); and the live connection: Live, Reconnecting
  or Offline. When the window has less room, the chain leaves the bar first, then the policy and the
  mode. There is one light theme and no theme switch.
- **Status and environment.** The **i** in the top bar always lists all of it, also what the bar has
  no room for: how this run was made and scored, each readiness check with its reason, the last
  answer of the API, and the environment the runs come from (for example "Single-host simulation",
  with the number of rounds and computers this rests on).
- **Navigation.** The pages stand in four groups by the job they serve: Round, Experiment, Evidence
  and Console. **Collapse** leaves the icons only, and the console remembers it. Point at an entry to
  see its keys. Below 1024 px the navigation opens from the menu button at the left of the top bar.
- **Live data.** Charts, tables and numbers update by themselves, usually within one to two seconds
  after a file is written. While you look at the newest round, the next one takes its place as soon as
  it is scored. On an older round, or with a drawer open, the page stays and offers "New round
  available". The pause button beside **Live** holds every page still; press it again to catch up. If
  the API stops answering, the last data stays on screen with the time it was loaded.
- **The URL holds the view.** Run, round, selected client, filters and toggles are URL parameters,
  so a link opens exactly the same view.
- **Every number has a source.** Hover or focus a number to see the endpoint and artifact it came
  from. Every chart has a source line and a "Table view".
- **Page header.** Every page starts with a breadcrumb (Console / page), the title, one sentence on
  what the page answers and the page's actions on the right. On Overview, Spectral, Clients and
  Attack monitor the breadcrumb continues into the run (experiment / round / open client) and the
  facts of the round stand at the right: clients, time, policy and decision rule. Audit log names the
  experiment. Each crumb links back to that level.
- **No such page, no access, a page that failed.** The navigation stays, the page says what happened
  and what to do, and the way back leads to the run you were looking at. Old links keep working:
  `/lab` opens the Studio's Quick run, `/login` the Overview.
- **Last viewed.** Each page remembers the run, round and client (or lab job) it last showed.
  Going back to a page through the side nav, a shortcut or the palette reopens the same client
  when the run is unchanged; opening a page whose URL names no run restores its last view.
- **Command palette (Ctrl+K, ⌘K on a Mac).** Type to search: go to any page, choose a run, switch
  experiment, switch round, open a client of the round by id, start a quick run (Detection Lab
  defaults, when the lab is enabled), open a Studio session or show the shortcuts. Up/Down choose,
  Enter runs, Esc closes. Every command says what it opens: a client its verdict, a round how its
  clients were judged, a run what it is, a page its keys. The letters that match are underlined.
  Before you type, **Recent** offers the runs, clients and sessions you looked at last, so Ctrl+K and
  Enter lead back to the one before. The list belongs to this browser tab and ends with it or when
  you sign out.
- **Notifications.** Short notices appear bottom right for a few seconds: a lab job finished, a
  value copied, a view saved, a quick run that could not start. At most three show; hovering or
  focusing them pauses the timer. Problems that need you to act stay on the page.
- **Banners.** Banners marked **Simulated** (dashed outline, no colour) say how a run was produced:
  "Simulator run", "Fast preview (synthetic lab run)" or "Lab run". Lab runs never appear in Benchmarks.
- **Panel states.** A panel shows a skeleton while loading, an empty state (an icon, one sentence
  and the command or button that fills it), an error with the request id and Retry, or "arrives in M4/M5" for features not built yet.

## Keyboard shortcuts

Press **?** for this list in the console. Shortcuts never fire while you type in a text field or
in an open list, where letters find an option.
Settings > Keyboard turns the single-key shortcuts off; Ctrl+K (⌘K) always works.

| Keys | Action |
|---|---|
| Ctrl+K (⌘K) | command palette |
| ? | keyboard shortcuts |
| g then o / s / c / m / t / b / a | Overview / Spectral / Clients / Attack monitor / Studio / Benchmarks / Audit log |
| r | choose a run |
| [ and ] | previous and next round |
| / | focus the table search (Clients, Audit log) |
| Esc | close the drawer or dialog |

In a table: Up/Down, Home/End and Page Up/Down move; Enter opens; Space selects a row; Shift+Up/
Down extends the selection; Ctrl+A (⌘A) selects every row; Esc clears the selection. A column
edge is a resize handle: drag it, or focus it and use Left/Right; Enter or a double-click resets.

## Overview

The selected round at a glance: the phase stepper (Validate and Spectral come from the round
result; Temporal follows the engine's capabilities: the milestone while Stage 2 is not built, the
stage itself since P3-01; Commit, Reveal and Settle in M5), six readings (clients, each verdict,
Stage 1 time against the NFR-1 budget) with a bar that shows how the round divides, the round trace
(the deciding score of every client with the threshold across it), an eigenvalue preview, the ten
highest-risk clients by combined score and the live event list. Select a tile to open Clients filtered by that
verdict. Select a row (or press Enter on it) to open the client drawer.

## Spectral

Why clients were flagged.

- **Spectrum.** Eigenvalues of the client matrix, largest first. The dashed threshold line appears
  only when the recorded threshold is on the spectral ratio (decision rule v1).
- **Decision statistic.** The per-client statistic the threshold applies to (projected peer score
  for decision rule v2), with the threshold line. The tips have the verdict's shape and colour, and the
  line below names the client closest under the threshold.
- **Clients in PCA space.** The first three principal components. Shape and colour come from the
  engine verdict. Drag to orbit, scroll to zoom, or focus the view and use the arrow keys and +/-.
  Reset, Top, Side and 2D change the view. Without WebGL the 2D view is used.
- **Verdict log.** Every verdict of the round with its reason in plain words, excluded clients
  first; a client's name opens its details, and the full record is on the Audit log page.
- **Simulation ground truth.** For simulated runs only, a switch rings the clients the simulator
  made attackers. It is off by default and never changes colours, which always come from the
  engine's verdicts (ADR-006).

## Clients

Every client of the round in one table. Filter by verdict, stage reached and client id; the count
shows how many match. The toolbar's **Views** menu saves the current filters, hidden columns,
widths and density under a name and applies or deletes saved views; **Columns** shows or hides
columns; **Compact rows** switches density. These are remembered in this browser until accounts
arrive (I-33). Select several rows (Space, Shift+arrows, Ctrl/⌘+click, Shift+click) to copy their
ids. The column of the deciding score draws the score with the threshold as a tick. The client id
column stays in place when the table scrolls sideways. The drawer shows the verdict, flags, every
score with its meaning, the reasons as sentences, evidence and policy hashes, the client's verdict
in every round of the run, and its audit records for this round.

The Temporal flag (Stage 2, ADR-019) reads **flagged** when Stage 2 changed the verdict (BLOCK, or
probation for an identity that joined late), **clear** when Stage 2 ran and kept Stage 1's
decision, and **not run by this record's policy** when the policy has no Stage 2. Stage 2 reasons
appear as sentences like the Stage 1 ones (`S2:PERSISTENT`, `S2:PROBATION`); the Persistence score
is the cosine of this round's direction to the client's own memory.

When the round's policy has attribution rules (`policies/attribution.yaml`, ADR-017), the table adds
**Suspected attack**, **Coordination**, **Confidence** and **First flagged**, and the drawer (here
and on the Spectral page) adds the ring id and the layers that drive the anomaly. This is the
engine's inference, not proof, and never changes a verdict. **Unknown** means the client was flagged
but matches no known pattern. Confidence is a margin between rule scores, not a probability. Under a
policy without attribution rules, such as the default one, the columns are absent.

## Attack monitor

One run at a glance: every client in every round (`GET /runs/{run_id}/attacks`). Each column is a
round, with what was measured in it above the verdicts: attackers caught, honest clients flagged
and, for runs that trained and tested a model, attack success and clean accuracy. A quantity the run
did not measure has no row. Select a round's name to select that round everywhere; open a verdict to
see that client. In the grid, Tab stops once and the arrow keys, Home and End move between verdicts.

For simulated runs the ground truth is shown next to the verdicts: attackers are listed first with
the dashed ring, "asleep" marks a sleeper that has not attacked yet, and the lower table compares
the suspected attack with the actual one. The **Simulation ground truth** switch hides all of it and
leaves only what the firewall knows. The page fills in by itself while a session runs.

## Studio

Build a federated network node by node and run it round by round through the real firewall. Needs
the API started with `DELORA_LAB_ENABLED=1` (otherwise the page shows that command) and the job
worker (`make worker`; `make dev` starts it). Everything the Studio runs is **Simulated**: the
attackers are injected by the simulator and no Studio run is ever part of a reported result.

The roles you give nodes (honest or malicious) are **your designation**. They stay in the console's
own database; the firewall never sees them. Wherever a role is shown it is drawn as a ring around
the node (a solid ring for honest, a dashed ring for malicious) and labelled "Designated role (you
assigned)", never in a verdict colour. Verdict colours only ever show what the firewall decided.

Tabs: **Scenarios**, **Sessions**, **Comparisons** and **Quick run**. `/lab` opens the Quick run tab.

### Scenarios and the builder

A scenario is a network: a mode (real LoRA training, the default, or the synthetic fast preview,
used by default only where this host cannot train the configured model), a number of rounds, a
seed and its nodes. Start from **New scenario** or from a preset in the gallery (clean, Sybil rings
of 20/40/60%, non-IID data, a sleeper ring, a late-joining ring, identity rotation when Stage 2 is
available, mixed). The builder has three columns:

- **Scenario**: name, mode, rounds, seed; **Start session**, **Duplicate**, **Delete**.
- **Nodes**: a table of every node. **Add node** opens a drawer for one node: join and leave round,
  local samples, data (IID or Dirichlet with a skew), and for a malicious node the attack (only the
  attacks the engine implements, with their parameters as the API describes them), its ring, the
  round it starts attacking and identity rotation. **Add honest nodes** and **Add Sybil ring** add
  many nodes in one step (a ring's members share the attack, trigger, target and any adaptive tactics). Select a row to
  edit or remove that node.
- **Composition**: node and malicious counts, the rings, and warnings: more than 60% malicious, a
  ring of one node, a node that starts after the last round, rotation without Stage 2.

**Scenario file**: **Export YAML** downloads the scenario (settings and every node, with a schema
version). **Import scenario** on the Studio page creates a scenario from such a file;
**Re-import…** in the builder replaces this scenario with a file. Both first show what would change
(settings before → after, nodes added, removed and changed field by field) and change nothing
until you confirm. A file the API cannot validate is refused with its reason.

Every limit (nodes per mode, rounds, samples, skew values, attack parameters) comes from
`GET /api/v1/capabilities`, so a form refuses exactly what the API would refuse.

### Sessions: the live run console

**Start session** freezes a copy of the scenario and opens its console.

- **Control bar**: Run round, Run 5, Run to end, Pause, Stop, a speed (fast, or one round per 1 s or
  3 s), the status and "Round X of Y". Pause and Stop take effect after the current round.
- **Network**: one tile per node, grouped by the verdict of the viewed round (or Absent, Waiting).
  A tile shows its role ring and a strip of its verdicts so far; tiles move between groups as the
  round's events arrive. Select a tile for that node's verdict, stage, reasons and history.
- **Roster**: add or edit nodes between rounds. Edits apply from the next round.
- **Spectral**: the round's projection, with the role rings drawn over the points.
- **Scoreboard**: designated role against merged or excluded over every node-round, with precision,
  recall and the honest false-positive rate, per round and in total.
- **Timeline**: what was added, removed or changed each round, and one cell per node and round.
  Drag "Viewing round" (or pick a round) to see the network as it was; **Back to latest** returns.

Each round is a normal run (`studio--<session>`), so Overview, Spectral, Clients and Audit log open
it too.

**Report** opens a printable page for the session (scenario, roster, scoreboard and charts, gates
touched, verdicts per round, every manifest and policy hash, software versions); print it to get an
A4 PDF. **Export** downloads the scoreboard or every verdict as CSV or JSONL.

### Comparisons

**Compare aggregators** in the builder runs the same scenario, seed and roster through four arms:
FedAvg, coordinate median and trimmed mean without the firewall, and the DeLoRA-Shield firewall
followed by trimmed mean. Each arm is a session of its own; the comparison page says whether every
arm used identical inputs and shows small multiples with one shared axis: malicious updates merged
and honest updates excluded per round, and in real mode the clean accuracy (CTA) and attack
success rate (ASR) of each arm's merged model. A synthetic comparison shows detection only and says
so: generated vectors have no accuracy. Arms without the firewall show their nodes as "Merged
without screening (no firewall)"; they have no run in Overview and their roster cannot be edited.

### Quick run

Runs a small round with a ratio of attackers, without building a scenario. Runs are executed by
the job worker: when none is running, a notice says so and gives `make worker`, and new runs wait
in the queue until one starts.

- **Real training** (the default) trains a LoRA adapter of the configured model (DistilBERT) for
  every client with the project's own training code; a round takes minutes. **Fast preview
  (synthetic)** generates update vectors, takes seconds and is never a result.
- Choose clients (5 to 20), attacker ratio (10% to 60%), label skew (Dirichlet alpha 0.1, 0.5, 1.0),
  attack (backdoor, noise, sign flip), rounds (1 to 5) and a seed. The choices and limits come from
  the API (`GET /api/v1/capabilities`), so the form refuses exactly what the API would refuse.
- One run at a time. The panel shows the current step in words and the worker's latest line, from live
  events. In a real run, training fills the first half of the progress bar and the firewall's rounds
  the second. Cancel stops the run and deletes its partial rounds. When it finishes, the verdict
  summary links to the run in Overview and Spectral.
- **Interrupted** means the worker stopped during the run (it was shut down or lost its
  heartbeat). The partial rounds are deleted; **Retry** queues the run again from the first round
  and the run panel shows the attempt number. Runs and their state survive an API restart.

## Benchmarks

Each gate shows its target, where the target comes from (proposal, NFR or pre-registered ADR), the
measured value and its status: **Pass**, **Missed** or **Not measured**. A gate is never shown as
passing without a run that measures it. Below: detection against attacker ratio (development and
held-out seeds), Stage 1 time against clients per round (E-5) and the V-1 baseline (attack success
and clean accuracy of FedAvg, median and trimmed mean without the firewall).

**Aggregation methods compared** puts the firewall next to six other methods on the same held-out
rounds (P2-08). Choose the attack and the measure; each cell is the mean over the seeds with the
lowest and highest seed below it. Attack success exists only for the backdoor.

## Audit log

The run's append-only `audit.jsonl`: one record per verdict, 50 per page (Next, Previous).
**Newest first** starts at the end of the log, so new verdicts appear at the top. Filter by verdict, reason code, client id, or "This round only". Select a record for every field,
including the engine's details. Views, Columns and Compact rows work as on Clients; select
several records to copy their evidence hashes.

## Policy

The policy files under `policies/`. The active one decides new rounds; every audit record cites a
policy by hash. Select a version for its rules in the order the firewall applies them, its parameters
and what each means. "Compare with" marks the
parameters that differ between two versions.

## Chain and ledger

See [CHAIN_VIEW](CHAIN_VIEW.md). Until M5 it shows that the contracts are not deployed.

## Users (Admin, server mode)

Lists accounts with their role, state (active, disabled, locked) and last sign-in. **New user**
asks for a username, a role and a first password that meets the policy. Per user: change the role,
reset the password, **Lift lockout** on a locked account, or **Disable account** (and **Enable account**). Changing a role, disabling or
resetting a password signs that user out at once. You cannot disable yourself, and the last
enabled Admin cannot be demoted or disabled.

The first Admin is created on the server: `delora-admin create-user --username NAME --role admin`.

## User activity (Admin)

Who did what in the console: sign-ins (also failed ones), lockouts, user changes, every quick run,
Studio change, session run and export, with time, client address and request id. Filter by user
and action; the filters and page are in the URL. **Export CSV** and **Export JSONL** download the
whole log.
This log is separate from the firewall's audit log on the Audit log page.

## System (Admin)

What an operator checks first, re-read every few seconds: **Readiness**, **Uptime**, jobs
queued and running, workers online; the readiness checks with their reasons (database, worker,
runs folder); versions (mode, API, engine, Python, database and its schema revision, start time);
the job queue by kind; disk use of the runs folder (measured at most once a minute) and the free
space of its file system; every worker with its heartbeat age; the API's recent error log lines
with their request and job ids; and the last failed or interrupted jobs with their reasons.
In local mode you are the Admin, so the page is in the navigation. See
[RUNBOOK](../ops/RUNBOOK.md) for what to do about each.

## Settings

The API connection (base URL, API version, run mode, active policy, lab and chain state, live
status), the Keyboard switch for single-key shortcuts, and the design reference: every component in every state, using live data. In a
development build, Shift+G shows the 4 px layout grid on any page.

## Changelog

- 1.15.0 (2026-12-23): choosing a run, status panel, navigation by job, page header with the round's facts, messages
  instead of empty pages, palette with verdicts and recent items, key `r` (refinement Phase 2).
- 1.14.1 (2026-12-23): Quick run describes real training as it is (DistilBERT, the default).
- 1.14.0 (2026-12-23): live data everywhere, round following and Pause; new look of the readings, round trace, score scale,
  policy rules and Studio panels (refinement Phase 1).
- 1.13.0 (2026-12-22): aggregation methods compared on Benchmarks; verdict log on Spectral (P5-11).
- 1.12.0 (2026-12-22): Attack monitor (P5-10).
- 1.11.0 (2026-12-22): suspected attack in the Clients table and the client drawer (P5-12); Stage 2 in the stage filter.
- 1.10.0 (2026-12-22): adaptive Sybil tactics in the scenario builder (P3-04); the Blocked tile and the Temporal phase follow the round's Stage 2 evidence.
- 1.9.0 (2026-12-22): Temporal flag states, Stage 2 reasons and the Persistence score (P3-01, P3-06).
- 1.8.0 (2026-12-17): real training is the default mode in the Detection Lab and the Studio; synthetic is labelled "Fast preview".
- 1.7.0 (2026-12-13): I-34: API and Worker status in the top bar, the System page.
- 1.6.0 (2026-12-12): I-33: sign-in, roles, Account menu, Local mode badge, Users, User activity.
- 1.5.0 (2026-12-12): I-32: comparisons, scenario files (export, import, re-import with a diff),
  session report and exports.
- 1.4.0 (2026-12-12): I-30, I-31: the Studio (scenarios, builder, presets, live run console)
  replaces the Detection Lab page; the Lab is its Quick run tab.
- 1.3.0 (2026-12-11): Detection Lab worker notice, Interrupted and Retry; form limits and the
  Temporal milestone come from the API's capabilities (I-27).
- 1.2.0 (2026-12-11): command palette, shortcuts, notifications, table views, multi-select,
  column resize, run breadcrumbs, last viewed (I-26).
- 1.1.0 (2026-12-11): single theme, page header, Simulated tag, empty states (I-25).
- 1.0.0 (2026-12-11): first version (I-24).
