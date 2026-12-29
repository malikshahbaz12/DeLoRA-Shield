---
title: Console user guide
status: living
owner: Shahbaz
version: 1.27.0
last_updated: 2026-12-30
applies_to: v1.0.0-rc.1
---

# Console user guide

The console answers four questions about a federated round: what happened, why each update was
flagged, how the firewall performs against its targets, and what was recorded. It cannot change a
verdict, a policy or a recorded run. This page describes the screens; what you can do with them, step by step, is in the
[user guide](../ops/USER_GUIDE.md). Two pages start new runs. The Studio builds simulated networks
and sends them through the real firewall, labelled Simulated. Live nodes takes updates from programs
on other computers.

Start it as [INSTALL](../../INSTALL.md) says (`make up`, http://localhost:8080), or from the code with `make dev`
(http://127.0.0.1:5173). The pictures show recorded runs: the round of the first eight pages is a real training run,
`e2_holdout` with 40% attackers; the Studio pictures are fast previews.

## Signing in and roles

![The sign-in page of a server](screenshots/sign-in.png)

In **local mode** (the default, `make dev`) there is no sign-in: the console runs as one local
Admin and the top bar says **Local mode** (its laptop icon alone when the window is narrow). The
API only listens on 127.0.0.1 in this mode.

In **server mode** the console opens on a sign-in page. After 12 hours without use you are signed
out and see "Your session ended. Sign in again to continue."; sign in again to continue where you were. Ten wrong passwords in
a row lock the account for 15 minutes; an Admin can unlock it sooner. The **Account** menu at the
right of the top bar shows your name and role, and has **Change password** (12 or more
characters, not your username, not a password known from data breaches; changing it signs out
your other browsers), **Set up second factor** and **Sign out**.

**Second factor.** With it, signing in also asks for a code of six digits from an authenticator app on your phone.
Set it up in the **Account** menu: type the key into the app, enter the code it shows, and keep the ten recovery
codes on paper; each signs you in once when the phone is gone. A server can demand it of Admins or of everybody;
until you have one you then see only the page that sets it up. An Admin can remove the second factor of somebody who lost
both, under **Users**.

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
  seed 3", an experiment, a day, the name of a Studio session or a live run, or an id. Up and Down
  move, Left and Right change the column, Enter opens.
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
- **Navigation.** The pages stand in five groups on the dark frame at the left: This round, This run,
  Experiments, Firewall and Console. The open page's entry has the page's own ground. **Collapse** leaves the icons only, and the console remembers it. Point at an entry to
  see its keys. Below 1024 px the navigation opens from the menu button at the left of the top bar.
- **The answer first.** Overview, Spectral, Model, Attack monitor, a Studio session, a comparison, Live
  nodes, Benchmarks, Policy and Chain and ledger open with one large panel. Its headline is worked out
  from the data on screen, for example "7 of 20 updates stopped at the firewall".
- **The heavy line.** A thick dark line in a drawing is the firewall: its threshold, or the wall between
  merged and stopped updates. Amber and red mark what it took out; grey marks what passed.
- **Live data.** Charts, tables and numbers update by themselves, usually within one to two seconds
  after a file is written. While you look at the newest round, the next one takes its place as soon as
  it is scored. On an older round, or with a drawer open, the page stays and offers "New round
  available". The pause button beside **Live** holds every page still; press it again to catch up. If
  the API stops answering, the last data stays on screen with the time it was loaded.
- **The URL holds the view.** Run, round, selected client, filters and toggles are URL parameters,
  so a link opens exactly the same view.
- **Every number has a source.** Hover or focus a number to see the endpoint and artifact it came
  from. Every chart has a source line and a "Table view".
- **Names and places.** The browser's tab and history show the name of the open page ("Clients | DeLoRA-Shield",
  "Session Late ring | DeLoRA-Shield"). A link opens a page at its top; Back, Forward and a reload return to where you
  were. Another round or an open client does not move the page.
- **Page header.** Every page starts with a breadcrumb (Console / page), the title, one sentence on
  what the page answers and the page's actions on the right. On Overview, Spectral, Clients and
  Attack monitor the breadcrumb continues into the run (experiment / round / open client) and the
  facts of the round stand at the right: clients, time, policy and decision rule. Audit log names the
  experiment. Each crumb links back to that level.
- **No such page, no access, a page that failed.** The navigation stays, the page says what happened
  and what to do, and the way back leads to the run you were looking at. Old links keep working:
  `/lab` opens the Studio's Quick run, `/login` the Overview.
- **No such run.** A link to a run or a round that was removed, or that was cut off on its way, says so
  and offers the newest one. A Studio session or a live run without a round yet is named, with the way
  to it. The page moves on by itself when the first round is there.
- **A round without verdicts.** Every page of the run says which of three reasons it has, and offers one
  way on: the round is under way (with how many nodes have trained, or have sent their update), it ended
  before the firewall judged it, or no firewall judged it. The verdicts appear by themselves.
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
  value copied, a view saved, a quick run that could not start. At most three show. Moving the
  pointer onto them or focusing them pauses the timer; a pointer that only rests where one comes up does not.
  When the control you are using is right there, they stand above it. Problems that need you to act stay on the page.
- **Banners.** Banners marked **Simulated** (dashed outline, no colour) say how a run was produced:
  "Simulator run", "Fast preview (synthetic lab run)" or "Lab run". Lab runs never appear in Benchmarks.
- **While it loads.** The mark stands in the middle of the window until the console knows who reads it. Then each panel
  shows grey placeholders with the rows, columns and height of what will take their place, so what you read does not move.
- **Panel states.** A panel shows a placeholder while loading, an empty state (an icon, one sentence
  and the command or button that fills it), an error with the request id and Retry, or the milestone of a feature that is not built yet.
  One Retry asks again for everything on the page that failed.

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

![Overview of a round with 20 clients: 12 allowed, 8 in quarantine, the score of every client against the threshold, and the spectrum](screenshots/overview.png)

The selected round at a glance: six readings (clients, each verdict, Stage 1 time against the NFR-1
budget) with a bar that shows how the round divides, and under it the phases of the round. Validate,
Spectral and Temporal come from the round's result; Commit, Reveal and Settle say how far the round is on
the chain, "not on the chain" when no bridge settles its run, and "not deployed" when there are no contracts.
Then the round trace (the deciding score of every client with the threshold across
it, and a sentence that names the closest client under it), the spectrum, the ten highest-risk clients
by combined score and the live event list. Select a tile to open Clients filtered by that verdict.
Select a row (or press Enter on it) to open the client drawer.

Three notices can stand above the figures, here and on Clients and Spectral:

- **Only format-checked.** Fewer updates arrived than Stage 1 needs to compare them (4 with policy
  0.3.0). They were checked for their format and allowed; nobody was compared.
- **Only measured.** The round's policy computes every score but has no thresholds yet (TinyLlama,
  policy 0.6.0), so everybody was allowed.
- **Under way.** The nodes of the newest round are still training; the link opens the Model page, which
  shows them one by one.

## Spectral

![Spectral: the projected peer score of every client; eight stand above the threshold](screenshots/spectral.png)

![Spectral, further down: the clients in PCA space, the spectrum and the verdict log](screenshots/spectral-clients.png)

Why clients were flagged. Pointing at a client in one figure marks it in the other.

- **The deciding score.** The statistic the threshold applies to (projected peer score for decision
  rule v2) for every client, with the threshold line. The tips have the verdict's shape and colour, and
  the line below says how many are above and which client is closest under it.
- **Clients in PCA space.** The first three principal components in a ruled box, on one scale, so
  distances can be compared. Shape and colour come from the engine verdict; the selected client is
  named, and clients that stand on one spot are counted. Drag to orbit, scroll to zoom, or focus the
  view and use the arrow keys and +/-. Reset, Top, Side and 2D change the view. Without WebGL the 2D
  view is used. The figure is worked out from the update files: when a run was copied without them, the
  page says so, and the scores and verdicts are complete all the same.
- **Eigenvalue spectrum.** Eigenvalues of the client matrix, largest first, linear or logarithmic. The
  dashed threshold line appears only when the recorded threshold is on the spectral ratio (decision
  rule v1).
- **How Stage 1 decided.** The rule of the policy that judged this round, in one sentence.
- **Verdict log.** Every verdict of the round with its reason in plain words, excluded clients
  first; a client's name opens its details, and the full record is on the Audit log page.
- **Simulation ground truth.** For simulated runs only, a switch rings the clients the simulator
  made attackers. It is off by default and never changes colours, which always come from the
  engine's verdicts (ADR-006).

## Clients

![Clients: every client of the round with verdict, reason and scores](screenshots/clients.png)

![One client opened: the verdict, why, and each score among the others](screenshots/clients-drawer.png)

Every client of the round in one table. Filter by verdict, stage reached, reason, flag and client id;
the count shows how many match. **Export CSV** writes the rows and columns on screen, in their order, with
the recorded values in full. The toolbar's **Views** menu saves the current filters, hidden columns,
widths and density under a name and applies or deletes saved views; **Columns** shows or hides
columns; **Compact rows** switches density. The browser remembers them; with an account, saved views
follow the user. Select several rows (Space, Shift+arrows, Ctrl/⌘+click, Shift+click) to copy their
ids. The column of the deciding score draws the score with the threshold as a tick. The client id
column stays in place when the table scrolls sideways. The drawer shows the verdict, flags, every
score with its meaning, the reasons as sentences, evidence and policy hashes, the client's rounds as
a row of marks against the threshold, and its audit records for this round. Rounds and audit lines are
links. Scorings that no longer count are folded away under the current one.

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

![Attack monitor: attackers caught, honest clients flagged, and the attack's settings](screenshots/attacks.png)

One run at a glance: every client in every round (`GET /runs/{run_id}/attacks`). Each column is a
round. At its head stands the trace of the round's scores with the threshold; pointing at a client
marks it in every trace. Below come attackers caught, honest clients flagged and, for runs that
trained and tested a model, attack success and clean accuracy. Every rate has its count (7 of 8
attackers), and a rate that is missing says why. The columns grow narrower with the number of rounds, so
one round and twenty both fit. Select a round's name to select that round everywhere; open a verdict to
see that client. In the grid, Tab stops once and the arrow keys, Home and End move between verdicts.

A run that no firewall judged shows what the attack did to the model instead of verdicts. Where that was
not measured either, the page only says why there are no verdicts.

For simulated runs the ground truth is shown next to the verdicts: attackers are listed first with
the dashed ring, "asleep" marks a sleeper that has not attacked yet, and the lower table compares
the suspected attack with the actual one. The **Simulation ground truth** switch hides all of it and
leaves only what the firewall knows. The page fills in by itself while a session runs.

![Under a policy that names attacks: what each stopped client is suspected of, next to what it did](screenshots/attacks-suspected.png)

A round is shown with the scoring that counts, which for the recorded runs is policy 0.3.0 and names no attack.
`.venv/bin/python -m delora_lab.replay e2_holdout/backdoor-r0.4-a0.5-s3 --policy 0.5.0` copies a recorded round, with
the verdicts another policy gave it, into a run of its own. The picture is that run.

For a run that is settled on the chain the page also shows what the attack cost: the stake each client lost,
and how much of it was burned and shared out. The number leads to the round on Chain and ledger.

![A rehearsal: four attackers quarantined twice, Blocked in the third round, 400 DLORA slashed](screenshots/attacks-stake.png)

## Model

![Model: one strand per node from the open-source model through the firewall](screenshots/model.png)

How the model of this round was made (`GET .../rounds/{round}/lineage`): from the open-source model,
through every node's update and the firewall, to the new model.

- **From the nodes to the new model.** One strand per node. It starts at the open-source model, reaches
  the firewall, and runs on into the new model only when the firewall allowed the update. **Table**
  shows the same as rows.
- **Model versions.** The model after each round, with the hash of its content. The page says when a
  round did not start from exactly the model before it, and when a file was changed after it was saved.
- **Where it comes from.** The model's name, commit and the sha256 of its weights, the data set and the
  LoRA settings, as the run recorded them. "Not recorded" for runs made before 2026-12-23.
- **Nodes of this round.** Verdict, reason, samples, training time and update hash per node; **Export
  CSV** writes them to a file.

While a round is under way the nodes appear one by one as they finish training; of a round that was stopped
the page says how many had. It also says when a round made no new model, because it only tested the firewall
or because too few updates were let through for a robust merge; when no firewall ran; when the updates were
generated (there is no model then); and when the nodes trained on their own data, which the server does not
know.

## Studio

![Studio: your scenarios and the presets](screenshots/studio.png)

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

![The builder: a ring of eight that joins at round 4](screenshots/studio-builder.png)

A scenario is a network: a mode (real LoRA training, the default, or the synthetic fast preview,
used by default only where this host cannot train the configured model), a number of rounds, a
seed and its nodes. Start from **New scenario** or from a preset in the gallery (clean, Sybil rings
of 20/40/60%, non-IID data, a sleeper ring, a late-joining ring, identity rotation when Stage 2 is
available, mixed). The builder has three parts:

- **Scenario**: name, mode, rounds, seed; **Start session**, **Duplicate**, **Delete**. If somebody else changed
  the scenario after you opened it, your save waits: the page says what is different now and offers **Load the
  newest** and **Save mine anyway**. **Delete** asks first and says what stays: sessions and comparisons that ran.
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

![A finished session: the network grouped by verdict, and the scoreboard](screenshots/studio-session.png)

**Start session** freezes a copy of the scenario and opens its console.

- **Control bar**: Run round, Run 5, Run to end, Pause, Stop and a speed (fast, or one round per 1 s or
  3 s), beside the readings that every role sees: the state, "Round X of Y" and how long the last round
  took. Pause and Stop take effect after the current round.
- **Network**: one tile per node, grouped by the verdict of the viewed round (or Absent, Waiting).
  A tile shows its role ring and a strip of its verdicts so far; tiles move between groups as the
  round's events arrive. Select a tile for that node's verdict, stage, reasons and history.
- **Roster**: add or edit nodes between rounds. Edits apply from the next round.
- **Spectral**: the round's projection, with the role rings drawn over the points, and beside it who was
  excluded in this round and why.
- **Scoreboard**: designated role against merged or excluded over every node-round, with recall,
  precision and the honest false-positive rate. Each rate has its count and its 95% interval. The
  interval treats every update as independent; updates of one node in several rounds are not, so the
  real uncertainty is larger, and the page says so.
- **Timeline**: how much of each round was excluded, and one cell per node and round. Choose a round
  here, in the slider or in the table of the scoreboard, and the whole page moves to it; **Back to
  latest** returns.

Each round is a normal run (`studio--<session>`), so Overview, Spectral, Clients and Audit log open
it too.

**Report** opens a printable page for the session (scenario, roster, scoreboard and charts with their
intervals, gates touched, verdicts per round, every manifest and policy hash, software versions); print
it to get an A4 PDF. It loads nothing from elsewhere, so a saved report stays readable. **Export** downloads the scoreboard or every verdict as CSV or JSONL.

### Comparisons

![A comparison: the same nodes through three other methods and the firewall](screenshots/studio-comparison.png)

**Compare aggregators** in the builder runs the same scenario, seed and roster through four arms:
FedAvg, coordinate median and trimmed mean without the firewall, and the DeLoRA-Shield firewall
followed by trimmed mean. Each arm is a session of its own; the comparison page says whether every
arm used identical inputs and shows small multiples with one shared axis, the arm with the firewall
dark and the others grey: malicious updates merged and honest updates excluded per round, and in real mode the clean accuracy (CTA) and attack
success rate (ASR) of each arm's merged model. A synthetic comparison shows detection only and says
so: generated vectors have no accuracy. Arms without the firewall show their nodes as "Merged
without screening (no firewall)"; they have no run in Overview and their roster cannot be edited.

### Quick run

![Quick run](screenshots/lab.png)

Runs a small round with a ratio of attackers, without building a scenario. Runs are executed by
the job worker: when none is running, a notice says so and gives `make worker`, and new runs wait
in the queue until one starts.

- **Real training** (the default) trains a LoRA adapter of the configured model (DistilBERT) for
  every client with the project's own training code; a round takes minutes. **Fast preview
  (synthetic)** generates update vectors, takes seconds and is never a result.
- Choose clients (5 to 20), attacker ratio (10% to 60%), label skew (Dirichlet alpha 0.1, 0.5, 1.0),
  attack (backdoor, noise, sign flip), rounds (1 to 5) and a seed. The choices and limits come from
  the API (`GET /api/v1/capabilities`), so the form refuses exactly what the API would refuse.
- In a real run every round is trained, judged and merged before the next one starts, so the next round
  begins from what the firewall allowed. The Model page shows the chain.
- One run at a time. The panel shows the current step in words and the worker's latest line, from live
  events. In a real run, training fills the first half of the progress bar and the firewall's rounds
  the second. Cancel stops the run and deletes its partial rounds. When it finishes, the verdict
  summary links to the run in Overview and Spectral.
- **Interrupted** means the worker stopped during the run (it was shut down or lost its
  heartbeat). The partial rounds are deleted; **Retry** queues the run again from the first round
  and the run panel shows the attempt number. Runs and their state survive an API restart.

## Live nodes

![Live nodes: four computers have a key, none has connected yet](screenshots/live.png)

Computers of other people join a run, train on their own data and send only their update. The full guide,
also for the owner of a node: [LIVE_NODES](../ops/LIVE_NODES.md). Needs `DELORA_LIVE_ENABLED=1` and a
running worker; otherwise the page says how to switch it on.

- **New live run**: a name, the model (DistilBERT or TinyLlama), the number of rounds and how many
  updates a round needs at least. That number cannot be lower than what Stage 1 needs to compare nodes.
- **Add node**: a name, then the node's key and the two commands for its computer. The key is shown once.
- The page shows who is connected, whose update has arrived, and what each node says about its samples and
  training time. **Judge now** ends the wait for the others. **Withdraw key** ends a node's part and drops
  its update from the open round. **Stop run** ends the run; judged rounds stay.
- **Last verdict** is what the firewall decided about each node in the last judged round. Select it to see
  why. The node itself is not told.
- A run can be made for nodes **with their own wallets**. The column **On the chain** then shows each node's address, its
  stake and how far it is in the round. Nodes put down the stake themselves, before they train
  ([LIVE_NODES](../ops/LIVE_NODES.md#nodes-with-their-own-wallets)).
- Judged rounds open on Overview, Spectral, Clients, Model and Audit log like any other run. Nobody
  told the server who is honest, so there is no recall and no false-alarm rate.

![A judged live run: five nodes allowed, three in quarantine](screenshots/live-judged.png)

*Five nodes with clean data and three with poisoned data ([how to repeat it](../ops/LIVE_NODES.md#add-corrupted-nodes)).
**How the model was made** shows the same round as a drawing:*

![Model: five strands reach the new model, three end at the firewall](screenshots/live-model.png)

## Benchmarks

![Benchmarks: five targets met, one missed, one not measured](screenshots/benchmarks.png)

Each gate shows its target, where the target comes from (proposal, NFR or pre-registered ADR), the
measured value with its count and 95% interval, and its status: **Pass**, **Missed** or **Not
measured**. A gate passes or misses on the measured value alone; where the interval crosses the target,
the sample is too small to settle the question. A gate is never shown as passing without a run that
measures it. Below: detection against attacker ratio (development and
held-out seeds), Stage 1 time against clients per round (E-5) and the V-1 baseline (attack success
and clean accuracy of FedAvg, median and trimmed mean without the firewall).

**Aggregation methods compared** puts the firewall next to six other methods on the same held-out
rounds (P2-08). Choose the attack and the measure; the dot is the mean over the seeds and the line runs
from the lowest to the highest seed. Attack success exists only for the backdoor.

## Audit log

![Audit log of a run that was scored twice](screenshots/audit.png)

The run's append-only `audit.jsonl`: one record per verdict, 50 per page (Next, Previous).
**Newest first** starts at the end of the log, so new verdicts appear at the top. Filter by verdict,
reason, policy, client id, or "This round only".

A round can be scored again later, with another policy. The log keeps every scoring, and the column
**Scoring** says which one counts: **Current** is what every other page shows, **Earlier** is history.
**Current scoring only** hides the rest.

Select a record for every field, every scoring of that client in the round, and the record as JSON.
**Export CSV** writes the columns on screen, **Export JSONL** the records exactly as the firewall wrote
them; both hold every record that matches the filters, not only the page. Views, Columns and Compact
rows work as on Clients; select several records to copy their evidence hashes. The log is append-only
by how it is written. It is not a hash chain: no record holds the hash of the one before it.

## Policy

![Policy 0.3.0: its rules in the order they are applied](screenshots/policy.png)

The policy files under `policies/`. The active one decides new rounds; every audit record cites a
policy by hash. Select a version for its rules in the order the firewall applies them, its parameters
and what each means. Values that the version's rule does not use are marked "not used". The list says
which version only measures, and holds the policy of the Studio's synthetic rounds too. "Compare with"
shows the parameters that differ between two versions, and beside each rule what the other version has
in its place; a switch shows all parameters.

## Chain and ledger

![Chain and ledger: the rounds on the chain, and one of them with each client from its hash to its stake](screenshots/chain-ledger.png)

What a round leaves on the chain. On the left stand the rounds that the bridge settles, on the right the chosen
one: each client from the hash it sent, over the update it showed and the firewall's verdict, to the report and
its stake. One sentence says who lost what, or what the round waits for and how long. Below stand the evidence
(the verdict table and its hash, worked out in your browser and compared with the one that was sealed on the chain and the
one in the report), the contracts with their rules and roles, and the recent events. The page follows a round while it happens. It never
signs or sends a transaction.

Where the contracts ask **validators**, the round also names who signed the report and why somebody refused
([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md#10-validators)).

When the run you selected is not on the chain, the page shows the newest round that is, and says why: the run was
never given to the bridge, it waits for its turn, the bridge cannot go on with it, or the bridge is stopped.

With today's policies no client can be Blocked, so a real round ends with "Nobody was reported". `make rehearse`
sends generated rounds with attackers through the whole way, marked **Simulated**.

![Chain and ledger without contracts: the life of a round and of its stake](screenshots/chain.png)

Without contracts the page explains the life of a round and shows three commands that start a chain, the bridge
and a rehearsal on this computer. See [CHAIN_VIEW](CHAIN_VIEW.md); for running the bridge
[BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md).

## Users (Admin, server mode)

![Users](screenshots/users.png)

Lists accounts with their role, state (active, disabled, locked) and last sign-in. **New user**
asks for a username, a role and a first password that meets the policy. Per user: change the role,
reset the password, **Lift lockout** on a locked account, or **Disable account** (and **Enable account**). Changing a role, disabling or
resetting a password signs that user out at once. You cannot disable yourself, and the last
enabled Admin cannot be demoted or disabled.

The first Admin is created on the server: `delora-admin create-user --username NAME --role admin`.

## User activity (Admin)

![User activity](screenshots/activity.png)

Who did what in the console: sign-ins (also failed ones), lockouts, user changes, every quick run,
Studio change, session run, live run and export, in words beside the action's code, with time, client
address and request id. The tiles count every kind of action; select one to see only that kind. Filter
by user and action; the filters and page are in the URL. **Export CSV** and **Export JSONL** download
what the filters show.
This log is separate from the firewall's audit log on the Audit log page.

## System (Admin)

![System of a server with PostgreSQL](screenshots/system.png)

What an operator checks first, re-read every few seconds: **Readiness**, **Uptime**, jobs
queued and running, workers online; the readiness checks with their reasons (database, worker,
runs folder); versions (mode, API, engine, Python, database and its schema revision, start time);
the job queue by kind; disk use of the runs folder (measured at most once a minute) and the free
space of its file system; every worker with its heartbeat age on a scale that marks when a worker counts
as gone; the API's recent error log lines
with their request and job ids; and the last failed or interrupted jobs with their reasons.
In local mode you are the Admin, so the page is in the navigation. See
[RUNBOOK](../ops/RUNBOOK.md) for what to do about each.

## Settings

![Settings](screenshots/settings.png)

**This console**: the API connection (address, live updates, active policy, Studio and chain, run
mode and what it rests on), the software versions to quote with a result or a problem (**Copy all**), the
row height of all tables, the switch for single-key shortcuts, and where the guides are. **Design reference**: every component
in every state, using live data. In a development build, Shift+G shows the 4 px layout grid on any page.

## Changelog

- 1.27.0 (2026-12-30): what stands on screen while a page loads (Q-13).
- 1.26.1 (2026-12-30): where a notice stands when the control in use is below it.
- 1.26.0 (2026-12-30): two people on one scenario, and the question before it is deleted
- 1.25.0 (2026-12-29): line numbers from 1, one form for every time, words in Settings
- 1.24.0 (2026-12-29): Names of pages, and the place on a page
- 1.23.0 (2026-12-29): a round without verdicts says which of three reasons it has; live runs by name; a round that
  merged nothing.
- 1.22.0 (2026-12-29): what a page says when its run or round is not there; one Retry for the page.
- 1.21.0 (2026-12-27): the second factor, nodes with their own wallets, validators, and why a run is not on the chain
  yet. Tasks step by step are in the new [user guide](../ops/USER_GUIDE.md).
- 1.20.1 (2026-12-24): the Users picture in the new look as well; Spectral shows the clients at the left and the spectrum at the right.
- 1.20.0 (2026-12-24): 25 of the 26 pictures taken again in the new look; the one of the Users page is still the old one. An installation without runs says so on every page.
- 1.19.0 (2026-12-24): navigation groups, the headline panel and the firewall's line. The pictures in this guide still show the look before 2026-12-24.
- 1.18.0 (2026-12-24): Chain and ledger with the bridge; slashed stake on the Attack monitor; the chain's phases on Overview (P5-09, P5-10).
- 1.17.0 (2026-12-24): pictures of every page; the start in containers.
- 1.16.0 (2026-12-24): every page as it is after refinement Phases 3 and 4. New: Model, Live nodes, the notices
  for rounds that were only format-checked, only measured or are under way, which scoring counts, counts
  and intervals beside rates, exports of what is on screen.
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
