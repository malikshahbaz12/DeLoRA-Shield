---
title: Console redesign, review and implementation plan
status: living
owner: Waqar, Shahbaz
version: 0.6.1
last_updated: 2026-12-24
applies_to: v0.5.0-dev
---

# Console redesign: review and implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans to implement this
> plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every main page one large panel, the display, with the page's answer, and draw the firewall's
threshold as one heavy line everywhere, without losing anything the console does today.

**Architecture:** New values for today's colour tokens and four new ones for verdict marks. One new
component (`Display`), one new mark (`FirewallLine`), and one headline function per page that works
its sentence out from API data. One light ground inside a midnight frame.

**Tech stack:** React 18, TypeScript, Tailwind CSS v4, SVG, Three.js / React Three Fiber. No new
library.

**Spec:** the team's redesign prompt of 2026-12-24 (not in the repository; its values that matter
are copied here). Where part 1 corrects the prompt, this plan is right.

For the two team members who decide on it and whoever builds it. Part 1 reviews the prompt, part 2
is the plan. **Status: built in the console on 2026-12-24. All tests were run
and pass (part 1.7).**

## Part 1. Review of the prompt

### 1.1 Verdict

The idea is right and belongs to this project: a measuring instrument with a quiet body and one
display, and the threshold as the only heavy line. Colour starts at that line; what passed is grey.
It should be built, with the corrections below. The prompt was written against commit `ace6302`;
52 commits have followed, so parts of it are already done and others would undo newer work.

The review was made by reading every page against the prompt, by measuring the colours, and by
building a trial copy of the console on recorded runs. After a second pass (1.5) it holds every
page this plan puts on a display, the client drawer, the frame and sign-in. The pages were looked at,
not tested. Eight of them were photographed at 1280, 1440 and 1920 px, five at 390 and 768 px; none
scrolled sideways. Not looked at: 60 clients, and the loading, empty and failed states.

### 1.2 Look and colour

The prompt's teal display was built and shown, and a navy one after it; the team wanted something
cleaner. The look now follows what respected products do and publish:

| Source | What it says or does | Here |
|---|---|---|
| [Linear, design refresh, March 2026](https://linear.app/now/behind-the-latest-design-refresh) | Navigation recedes; "structure should be felt not seen" | Muted entries; the open page's entry belongs to the page |
| [Cloudflare Radar redesign, October 2026](https://blog.cloudflare.com/radar-redesign/) | Equal boxes give everything the same weight; lead with one thing | One display per page, the rest quieter below |
| [Carbon, dashboards](https://www.carbondesignsystem.com/building-blocks/data-visualization/dashboards) | The most important data has the highest contrast and the largest area | Headline 32 px, the line as the only heavy stroke |
| [Vectra AI, security dashboards](https://www.vectra.ai/blog/how-to-design-better-security-dashboards) | "Put the primary answer first" | The headline is the answer, not the name of a chart |
| [Stripe, accessible colours](https://stripe.com/blog/accessible-color-systems) | Colours darkened until they are readable look muddy | Verdicts have one value for words and a brighter one for marks |

So: white panels on a near-white page, near-black text, one blue for what can be clicked or is
selected, and colour in a drawing only where the firewall acted.

An all-white version of this was built and shown too, and the team wanted more character. So the console
now stands in a **midnight frame** (`#0b1836`): the side navigation and the mark's half of the sign-in
page. The entry of the open page has the page's own ground and runs out of the frame. The piece cut off
the shield is amber, as every stopped update is. No panel or page is dark.

Distance is OKLab × 100. The aim is 15 for normal sight and 8 for colour-deficient sight.

| Pair | Today | New, words | New, marks |
|---|---|---|---|
| Quarantined and Blocked | 11.0 | 15.1 | 16.4 |
| the same, red-green colour blindness (lower value) | 3.8 | 8.2 | 10.5 |
| Allowed and Blocked, red-green colour blindness | not measured | 7.3 | 7.6 |
| Allowed and Rejected | 17.1 | 12.9 | 16.5 |

Every text pair has a contrast of at least 4.5:1, every mark at least 3:1 on white. Allowed and
Blocked stay under the aim for red-green colour blindness, so shape and word always go with them.

### 1.3 Already done since the prompt was written

- The audit log no longer claims a hash chain; a test forbids the words.
- The run picker is one plate with hairlines and can be searched.
- Exports, counts beside rates and 95% intervals exist.
- The 3D view has a ruled box with real coordinates, needles to the floor and labels for clients on
  one spot. The prompt's "room" and its `stacksOf` would be a step back.

### 1.4 Decisions

| # | The prompt | The problem | Decision |
|---|---|---|---|
| D1 | Work on `feat/console-display` | The team works on `main` only | One commit per task on `main`; push after the team has looked |
| D2 | Its code samples replace whole components | They would drop newer work: scores on the needles, pointing from one chart to another, "only measured" rounds, the picker's structure, the drawer navigation | Keep today's components and change only their drawing |
| D3 | A client's mark floats above its bar | client-15 passed by 0.002, but its mark stood above the line, as if stopped | A mark stands above the line only if the score does; otherwise it is drawn inside the bar |
| D4 | Passed updates are grey in traces | Its code still colours some of them green | Grey (`ink-subtle`) in every drawing; green only beside the word "Allowed" |
| D5 | "87.5% of the attackers were stopped" | The same number stands in the readouts and in the matrix, and the headline has no count | "7 of 8 attackers were stopped in this round" |
| D6 | "No attacker was stopped" when recall is 0 | Untrue in spirit for a sleeper ring that has not attacked yet (recorded run, round 0: 8 attackers, 0 attacking) | "No attacker is active in this round yet" |
| D7 | "0 of 15 malicious updates reached the model" | The fast preview trains no model | "0 of 15 malicious updates were merged" |
| D8 | The line runs through every arm of a comparison | Three arms have no firewall | The heavy line only in the arm with the firewall; a hairline in the others |
| D9 | The 2 px line is unique | Finished round ticks, the loading line and `MergeFigure` also use heavy ink | Ticks `ink-subtle`, loading line 1 px, `MergeFigure`'s firewall becomes the line. 2 px accent stays for selection and focus |
| D10 | "> 0.285" in the Clients header | The toolbar already says it at every width | Leave it out |
| D11 | Links are only coloured | Colour alone does not mark a link | Links are underlined; navigation, buttons and tiles are not |
| D12 | Five navigation groups for 13 pages | Model and Live nodes came later | Model goes to "This round", Live nodes to "Experiments" |
| D13 | Tables belong on the body, but the attack matrix on the display | It contradicts itself | The whole matrix on the display: tried, and the ring reads as one block |
| D14 | Policy in one column | The version list would fall below the fold | Two columns stay; the rules go on the display at the right |
| D15 | A four-phase track on Chain | `RoundLife` is newer and explains more | `RoundLife` on the display |
| D16 | Says nothing about Model, Live nodes and the chain's ledger | They did not exist | Tasks 5, 9 and 10 |
| D17 | Allowed and Rejected | Too close for colour alone | Values stay; they never stand side by side as colour only: grey dot against triangle, and both carry their word |

One light theme stays. There is no dark mode and no switch.

### 1.5 The second pass

The first trial was good and not yet finished work. Looking at it critically changed this:

| Page | What was weak | What it is now |
|---|---|---|
| Benchmarks | Each target stood somewhere else on its ruler, so seven rows had to be read one by one | All targets stand on one upright line; each ruler stays linear from zero in its own unit |
| Policy | A list of rules with a version number as its headline | The way of an update: down through the rules, each a bar across it. The headline says the threshold |
| Live nodes | Four numbers and a table | Who still has to send, and whose update has arrived; after the verdict the firewall's wall stands between merged and stopped |
| Chain | Not drawn | The firewall is the line across the strands of stake. A closed round says who lost how much |
| Model | Strands ran through the names; the firewall stood at the far right; the table was cut off | Names in a free column; the firewall nearer the middle; what passed runs on in ink; the table has the full width |
| Spectral | The rule left a hole under the spectrum | The rule is the foot of the display; the spectrum is as tall as the 3D view |
| Overview | The main chart did not say the stopped scores | It does |
| Sign-in | Not drawn | The project's mark at full size, cut by the line |

Building it also found faults that reading would not have: stakes arrive as decimal text and cannot be
added as whole numbers (task 10); on a phone the actions of a display were cut off, "Add node" among
them (task 1); a button tile beside a taller one lost its line (task 1); at 1280 px Policy had no room
for two columns (task 9).

### 1.6 The third pass

Every page was then looked at in the console itself at 390, 768, 1280, 1440 and 1920 px, with 20 and 60
clients, with rule v1 and v2, and while loading, after a failure and in an installation without runs.

| What was wrong | What it is now |
|---|---|
| An installation without runs: Clients, Model, Attack monitor and Audit log went on loading for ever | They say "No runs yet" and lead to the Studio, as Overview did |
| The gauge of a v1 round had its own scale, so 0.391 stood higher than the 0.5 beside it | One scale for both |
| The firewall's threshold was still dashed in the spectrum, the client's history and the run picker | Solid, 2 px; the targets of the proposal stay dashed |
| On a phone and a tablet the firewall stood in the names of the Model drawing | It never does; a small screen scrolls |
| On a phone the threshold's label took the room of the bars | Narrower margins and a shorter label |
| "0 of 0 clients" when nothing could be read | No count without data |
| Preset buttons lay over the next preset at 1280 px | Two columns there, one beside the scenarios from 1400 px |

### 1.7 The tests

On 2026-12-24 every suite was run for the first time since the redesign began, on copies of the runs. All of them
pass now: the console's unit tests, the browser tests with the API, a worker, live updates, a sign-in in
server mode and a round settled on local contracts, the Python tests and the contract tests. The 20
pictures of the visual tests were taken again. Most first failures were tests that still looked for
the old headings. These were faults of the console:

| What was wrong | What it is now |
|---|---|
| The groups of the navigation had no name for a screen reader: an id held a space | Named |
| The smaller margin of the 3D plot (task 4) cut the lowest numbers of some rounds | 40 px again |
| The drawer of a client covered the 3D plot, which stood at the right | The plot stands at the left (7 of 12), the spectrum at the right (5 of 12); this replaces task 4's order |
| The score over a bar and the verdict in the Model drawing were part of a button whose name says them in other words | They stand beside the button |
| Clients was 4 px too wide at 1440 px, the gates 7 px at 1280 px | They fit |
| A new Studio session asked for the rounds of a run that was not written yet (404) | Asked for once a round is there |

And two of the API:

| What was wrong | What it is now |
|---|---|
| A run removed while the API read it made the list of policies fail (500) | Lists leave it out; asked for itself, it is a 404 `removed` |
| A new database opened by the API and the worker at the same moment could say "database is locked" | The second one waits its turn |

## Global constraints

- Only files under `delora-dashboard/` and `docs/` change, and the colours of the printed report
  (task 1). No API behaviour, engine, policy, contract or recorded result.
- Nothing disappears: every control, text, number, shortcut, link, `aria-label` and `data-testid`
  of today stays unless a task names it.
- At most one display per page. Its headline is an `h2`, comes from API data and is true while
  loading, after an error and for an empty round.
- The words `gradient`, `purple` and `dark:` fail the theme guard, even in a comment. No digits
  directly in JSX text. `cn` does not resolve conflicts: replace a class, never add a second one.
- Verdict is always colour, shape and word.
- "Simulated" stays wherever it stands today.
- No new library. No tag, no branch, no force-push.
- Each task ends with `npm run lint && npm run typecheck`, and with `npm test` if the team allows
  running the console's tests for this work. Today: 762 unit tests in 70 files listed, 145 browser
  tests in 17 files. If tests may not run, the commit message says so.

### Colour values

| Token | Value |
|---|---|
| canvas | `#f7f8fa` |
| surface | `#ffffff` |
| surface-sunken | `#f3f5f8` |
| border | `#e3e7ed` |
| border-strong | `#afbac9` |
| ink, and the frame's ground | `#0b1836` |
| ink-muted | `#465064` |
| ink-subtle | `#667085` |
| accent | `#1550c8` |
| accent-hover | `#0f3f9f` |
| accent-weak | `#eaf1fe` |

| Verdict | Words and icons | Their ground | Marks: bars, dots, lines |
|---|---|---|---|
| allow | `#0b7a5b` | `#e6f5ef` | `#16a37a` |
| quarantine | `#995c00` | `#fef3dc` | `#d97b00` |
| block | `#a20b2c` | `#fdecee` | `#d92d45` |
| reject | `#4c566a` | `#eff1f5` | `#667085` |

## Review focus

Each line has its test in the task named.

1. A passed score just under the threshold: its mark must not stand above the line (task 2).
2. A sleeper ring before it wakes: the headline must not speak of a failed defence (task 6).
3. A round with one update: "The one update was merged", not "All 1 updates were" (task 7).
4. A run nobody judged: no line, no wall and no claim about a firewall (tasks 5, 6, 8 and 9).
5. Loading and failed answers: the headline stays true and the page keeps its height (tasks 3, 4, 7).

## Part 2. Tasks

The boxes are left open: each task counts as done when its tests have passed.

New tests go into `src/pages/displays.test.tsx` unless a task names another file. Paths are relative
to `delora-dashboard/`.

### Task 1: Palette, display and surfaces

**Files:** create `src/design/primitives/Display.tsx`; modify `src/design/tokens.css`,
`src/design/tokens.ts`, `src/components/charts/useChartColors.ts`, `Panel.tsx`, `Button.tsx`,
`src/components/shared/StatTile.tsx`, `src/components/settings/Foundations.tsx`, `DesignReference.tsx`, `public/favicon.svg`; test
`src/design/tokens.test.ts`, `e2e/flows.spec.ts`.

**Produces:**
- `Display({ title, lede?, actions?, children?, foot?, className? })`: a `section` named by its `h2`.
- Tokens `--ds-allow-mark`, `-quarantine-mark`, `-block-mark`, `-reject-mark`. `useChartColors()` and
  `cssVar` in `src/lib/verdicts.ts` give these; `text-*` and `border-*` keep the readable values.
- `StatStrip({ …, onDisplay?: boolean })` replaces its `className` prop.
- `MARK_REST` and `MARK_CUT` in `design/brand/Mark.tsx`; `MARK_PATH` stays and joins them.

- [ ] Change the expected values in `tokens.test.ts` to the tables above. New pairs: each mark on
  `ds-surface` at least 3:1. `ink-subtle` now reaches 4.5:1 on every ground, so the test that says it
  does not goes, and with it the rule "on white only". In `flows.spec.ts` the canvas becomes
  `rgb(247, 248, 250)`.
- [ ] Set the values. In `@theme inline` also `--background-color-*`, `--fill-*` and `--stroke-*` of the
  four verdicts, set to the marks, so `bg-quarantine` is a mark and `text-quarantine` a word. Page
  width 1600 px. Base style for `a`: 1 px underline, 3 px offset; `no-underline` in `buttonClass`.
- [ ] `Display`: `data-display`, `rounded-lg border border-border bg-surface`, header `px-6 pt-5`,
  title `text-xl sm:text-2xl font-semibold tracking-heading`, lede `max-w-[84ch] text-ink-muted`. Its
  actions wrap (`max-w-full flex-wrap`): the display hides what sticks out, so a row that does not
  wrap loses buttons on a phone.
- [ ] `Panel` and `StatStrip`: `rounded-lg`, the same 1 px border. In a display the strip is square with a
  hairline above it, and its first tile has `pl-6` (below `lg` every tile), so its name stands under
  the headline. A tile that is a button is `flex flex-col justify-start`; otherwise the browser
  centres its content.
- [ ] `Station` has no ground of its own: today a white square shows on the selected model version.
- [ ] Design reference: the marks as a group of their own.
- [ ] Tab icon: ground `#0b1836`, bars white, the cut-off piece `#ffb224`.
- [ ] The printed report (`delora-api/src/delora_api/studio/report.py`) takes the same ink, muted, border
  and subtle values. `tests/baseline/responses/getSessionReport.json` stays as it was recorded: of a
  page it is compared by status and type only.
- [ ] Commit `feat(console): new palette and the display surface`.

### Task 2: The line in every drawing

**Files:** modify `src/components/charts/PlotParts.tsx`, `RoundTrace.tsx`, `ScoreScale.tsx`,
`EigenScreeChart.tsx`, `src/components/shared/ChartFrame.tsx`, `VerdictBar.tsx`,
`src/components/round/RoundStrip.tsx`, `src/components/studio/RoundTicks.tsx`, `src/app/Layout.tsx`,
`src/components/benchmarks/GateScale.tsx`; test `charts.test.tsx`.

**Produces:**
- `FirewallLine({ y, from, to, labelX, value, note?, large? })`: solid, 2 px, `stroke-ink`.
- `ChartPlacement.display?: { title; lede?; foot? }`: the frame draws a `Display` instead of a panel.
- `LineRuler({ value, max, threshold, verdict, className? })`: a row's piece of the line.
- `ScoreCell` gains `lineOnly?: boolean`; `EigenScreeChart` gains `height?` and `sentence?`.

- [ ] Tests: the line is one solid element and stands over the bars; a client 0.002 below the
  threshold has its mark below the line; a score of -0.1 draws a bar below zero; a rejected client
  has a mark and no bar; on a display without scores the title and the foot remain; needle values and
  pointing between charts still work.
- [ ] `RoundTrace`: bars up to 28 px on a display and 18 px in a panel, never under 3 px. Grey
  (`border-strong`) up to the line, verdict colour above it. Marks as in D3. Plot insets: display
  left 72, right 148 with a line; panel 44 and 132. The line runs edge to edge on a display.
- [ ] Rule v1 judges the whole round (`threshold.statistic === "spectral_ratio"`): no line across the
  clients. Stopped bars are coloured from zero up. On a display a round gauge of 224 px stands at the
  right (`data-testid="round-gauge"`) with `result.spectral_ratio`, the line and "The round 0.391". It
  stands on the scale of the clients: equal heights are equal numbers.
- [ ] Lede on a display: "Projected peer score of every client. Closest below the threshold:
  client-15, by 0.002." For v1: "…, so it stands beside the clients."
- [ ] In tables the pieces join into one line down the column (`-inset-y-4`, `w-0.5`).
- [ ] Allowed is `border-strong` in `VerdictBar` and `RoundStrip`; round ticks and loading line as D9.
- [ ] Commit `feat(console): one firewall line in every chart`.

### Task 3: Frame and Overview

**Files:** modify `src/app/routes.ts`, `src/components/shell/SideNav.tsx`, `TopTelemetryBar.tsx`,
`PageHeader.tsx`, `src/components/round/RoundPhaseStepper.tsx`, `src/pages/OverviewPage.tsx`.

**Produces:** `roundAnswer(result: { n_clients; verdict_counts }): string`.

- [ ] Tests: `roundAnswer` gives "7 of 20 updates stopped at the firewall", "All 20 updates passed
  the firewall", "No client sent an update in this round". With every client rejected the counts
  remain. While the round loads the headline is "Reading the round". The API going away still shows
  exactly four stale notes.
- [ ] Groups: This round (Overview, Spectral, Clients, Model), This run (Attack monitor, Audit log),
  Experiments (Studio, Live nodes, Benchmarks), Firewall (Policy, Chain and ledger), Console. The
  order of `ROUTES` does not change; the palette and the shortcuts use it.
- [ ] Navigation on `frame`, top bar on white. Items `text-ink-muted`; current page `nav-here`, on the
  page's ground and out to the frame's edge; icons 16 px. The drawer below 1024 px stays.
- [ ] Phase rail on one line, `whitespace-nowrap`. Unbuilt phases show mark and name; the reason stays
  in the tooltip and the accessible name. Checked at 1280 px: it fits.
- [ ] Overview: header, display (trace 256 px with `scores`, foot = `VerdictBar` and today's tiles), rail, then
  clients at risk (8 of 12) beside spectrum and live events (4 of 12).
- [ ] Commit `feat(console): quiet frame, and Overview on the display`.

### Task 4: Spectral, Clients and the drawer

**Files:** modify `src/pages/SpectralPage.tsx`, `src/components/spectral/ClusterCanvas3D.tsx`,
`ClusterScatter2D.tsx`, `plotFrame.ts`, `src/components/round/Stage1Rule.tsx`,
`src/components/clients/ClientDrawer.tsx`, `src/pages/ClientsPage.tsx`.

**Produces:** `spectralAnswer(result: { eigenvalues }): string`; `Stage1Rule` gains `bare?: boolean`.

- [ ] Tests: "One direction holds 14.2% of this round", "No spectrum was recorded for this round";
  after an error "This round could not be read"; `/clients` has no display on the page itself.
- [ ] Display: spectrum, 368 px (4 of 12), clients in PCA space, 420 px (8 of 12); lede
  `screeCaption`; actions are the camera buttons and 3D/2D. Foot: `Stage1Rule bare` on
  `surface-sunken`, in one row: heading, rule, link. Below: rail, trace, verdict log.
- [ ] The share of variance and the clients left out move into the line under "Clients in PCA space".
  `plotView`: `first` 40 becomes 32, so the box is larger and its lowest number is still whole.
- [ ] 3D and 2D: passed clients `ink-subtle`, stopped ones in their colour with a needle of the same
  colour; the legend says the same. Box, scales, `piles` and the keyboard stay.
- [ ] Drawer: the verdict, the flags, the deciding score at 32 px and its meaning stand in an
  section named "Verdict" at the top of the drawer, on `surface-sunken`. The score leaves "Why", so it is not said twice.
- [ ] Commit `feat(console): Spectral and the client drawer on the display`.

### Task 5: Model

**Files:** modify `src/pages/ModelPage.tsx`, `src/components/model/MergeFigure.tsx`,
`lineageText.ts`; test `src/pages/measured.test.tsx` and the Model page's own tests.

**Produces:** `modelAnswer(l: Lineage): string`, `modelLede(l: Lineage): string`.

- [ ] Tests for `modelAnswer`: "5 of 8 updates went into the new model"; under way "5 of 20 nodes have
  trained"; judged only "This round made no new model"; no firewall "All 20 updates were merged
  without a firewall"; count missing "The firewall chose the updates of this model".
- [ ] The figure stands on the display. Its firewall is the line: solid when judged, dashed while
  waiting, absent when nobody judged. A stopped strand ends there with its mark; a passed one has none.
- [ ] Behind the names every strand goes on at one place (longest shown name × 7.25 px + 18 px), so no
  strand runs through a name. The firewall stands 30% of the width before the new model, at least
  128 px. After it a merged strand is ink, 1.75 px.
- [ ] Below: "Model versions" beside "Where it comes from" (400 px), then the nodes at full width, so
  that the update's hash is not cut off at 1440 px.
- [ ] Commit `feat(console): Model on the display`.

### Task 6: Attack monitor

**Files:** modify `src/pages/AttacksPage.tsx`, `src/components/attacks/AttackMatrix.tsx`,
`RunTape.tsx`, `AttackReadings.tsx`, `attackModel.ts`; test `AttacksPage.refined.test.tsx`,
`attackModel.test.ts`.

**Produces:** `attackAnswer(round: AttackRound, showTruth: boolean): string`.

- [ ] Tests for `attackAnswer`: "7 of 8 attackers were stopped in this round"; "Every attacker was
  stopped in this round"; "No attacker was stopped in this round"; attackers present but none
  attacking: "No attacker is active in this round yet"; truth hidden: "7 of 20 updates stopped in this
  round" or "Every update passed the firewall in this round"; no verdicts: "No firewall judged this
  round".
- [ ] One display at full width for any number of rounds: switch, readings, matrix, notes. Suspected
  attack, settings and stake stand below. Readings without ground truth stay.
- [ ] Icon cells: a grey dot of radius 2.5 for passed, the verdict's shape at radius 6 for stopped,
  rows 28 px; the key shows the same marks. Ruler cells use `LineRuler`, and group rows carry the line.
- [ ] First column `pl-6` and 248 px wide (today 232), so "(false-positive rate)" is not cut; last column `pr-6`.
- [ ] The tape is cut by the same line, solid; for v1 stopped bars are coloured from zero up.
- [ ] Commit `feat(console): Attack monitor on the display`.

### Task 7: The wall of a Studio session

**Files:** modify `src/pages/StudioSessionPage.tsx`, `src/components/studio/NetworkView.tsx`; test
`StudioSessionPage.test.tsx`.

**Produces:** `networkAnswer(tiles: readonly Tile[], view: number | null): string`; `NetworkView`
gains `firewall: boolean`; `MOVE_MS = 420`.

- [ ] Tests for `networkAnswer`: "20 nodes are waiting for the first round", "8 of 20 updates stopped
  at the firewall", "All 12 updates were merged", "The one update was merged", "No node sent an update
  in this round". While loading "Reading the session"; after an error "The rounds of this session
  could not be read". `firewall-wall` exists in a firewall session and not in a baseline arm.
- [ ] Merged nodes left (7fr), the 2 px wall, stopped nodes right (5fr); stacked below `md`. A node
  crosses in 420 ms, not at all with reduced motion. Without a firewall: no wall, no right side.
- [ ] Run controls and readings are the display's foot, on `surface-sunken`. "Simulated" moves beside
  the headline, so the controls stay on one row at 1440 px. Node (5) and Roster (7) stand below.
- [ ] Commit `feat(console): the firewall as a wall in a Studio session`.

### Task 8: Comparison

**Files:** create `src/components/studio/ArmLanes.tsx`; modify `src/pages/ComparisonPage.tsx`; test
`ComparisonPage.test.tsx`.

**Produces:** `ArmLanes({ arms: readonly ComparisonArm[] })`,
`comparisonAnswer(c: Pick<Comparison, "arms">): string`.

- [ ] Tests: "With the firewall, 0 of 15 malicious updates were merged"; without attackers "With the
  firewall, 36 of 38 honest updates were merged"; "The firewall arm has not finished a round yet";
  "No arm of this comparison runs the firewall". The drawing is one image whose label says every
  number, and it has exactly one `arm-wall`.
- [ ] One block of 68 px per arm, two lanes of 20 px, one scale for all. Merged malicious hollow,
  merged honest grey, kept out solid ink; no verdict colours. The line as in D8.
- [ ] Commit `feat(console): every arm of a comparison on one scale`.

### Task 9: Benchmarks, Policy, Live nodes, sign-in, Studio lists

**Files:** create `src/components/live/ArrivalWall.tsx`; modify `src/pages/BenchmarksPage.tsx`,
`src/components/benchmarks/GateScale.tsx`, `src/pages/PolicyPage.tsx`,
`src/components/policy/RuleList.tsx`, `src/pages/LiveNodesPage.tsx`,
`src/components/live/liveText.ts`, `src/pages/LoginPage.tsx`, `StudioPage.tsx`, `AuditPage.tsx`; test
`gates.test.tsx`.

**Produces:**
- `gatesAnswer(counts: { pass; missed; not_measured }, all: number): string`
- `gatePlace(gate: Gate): { at: (v: number) => number; end: number }`, percent of the ruler's width
- `policyAnswer(p: PolicyDetail): string`; `RuleList` gains `path?: boolean`
- `liveAnswer(run: LiveRun, judged?: { allowed: number; all: number } | null): string`
- `ArrivalWall({ nodes: readonly LiveNode[], verdicts: ReadonlyMap<string, Verdict> | null, now })`

- [ ] Tests for `gatesAnswer`: "5 of 7 targets met", "No target has been measured yet".
- [ ] Tests for `gatePlace`: `at(gate.target)` is 50 for every recorded gate; for a target of 2 s
  (`lt`) `at(0)` is 0 and `at(0.8)` is 20; for recall ≥ 80% `at(1)` is 62.5; for a target of 0% `at(0)`
  is 50; no interval leaves 0 to 100. The two positions in `gates.test.tsx` (80 and 87.5) change with
  this; `gateScaleMax` and its tests stay.
- [ ] Benchmarks: gate table on the display, today's three tiles as its foot, intervals and key kept.
  A missed target stays exactly as visible as a met one. The scale is linear with 50 / max(target,
  max − target) percent per unit; a rate's ruler ends at 100%. The targets' line is 1 px `ink-muted`,
  because 2 px ink belongs to the firewall. From 1280 px the pieces join down the table; below, the
  rows are too tall and each keeps its own tick. The interval's text has its own ground.
- [ ] Tests for `policyAnswer`: "A score above 0.285 is quarantined"; a policy that only measures "This
  policy measures and quarantines nobody"; rule v1 "Clients are judged only when their round stands
  out". While loading "Policy 0.3.0".
- [ ] Policy: `RuleList path` draws the way of an update as a 2 px `ink-subtle` line at the left. A rule
  that stops is a 24 px bar of 2 px ink across it, dashed when it can never be met; the last rule is a
  grey dot. Rules at 16 px. "Compare with" is the action. The facts are the foot, three columns.
- [ ] Two columns from 1400 px (versions 476 px). Below that: display, versions, parameters.
- [ ] Tests for `liveAnswer`: "The run is waiting for its first node", "No node has sent its update
  yet", "3 of 5 nodes have sent their update", "The firewall is judging 5 updates", "5 of 8 updates
  were merged in the last round", "The run has finished", "The model could not be prepared".
- [ ] Live nodes: display with `ArrivalWall`, the run's actions, and its readings as the foot; the lede
  is the run's name and `standing(run)`. A hollow mark has not sent, a solid one has, as on the
  chain. A round under way has a hairline in the middle; the 2 px wall stands only after the verdict.
  No role rings: nobody knows a real node's role. The table stays in its panel.
- [ ] Test for `ArrivalWall`: a node whose key was withdrawn is not waited for; with every node merged
  the right side says "No update was stopped in this round."
- [ ] Sign-in: from `lg` two halves. Left, on `frame`, `MARK_REST` in `ink`
  (white there), `MARK_CUT` in amber and the line across the whole half, `aria-hidden`; right the form as it is.
- [ ] Studio: from 1400 px the presets become a compact list beside the scenarios. Audit log: the date
  and the hash muted, no group rows. Both without a display.
  From 1400 to 1600 px the scenarios show the date without the time, which is in the hover text.
- [ ] Commit `feat(console): Benchmarks, Policy, Live nodes and sign-in on the display`.

### Task 10: Chain and ledger

**Files:** modify `src/pages/ChainPage.tsx`, `src/components/chain/LedgerPanels.tsx`,
`RoundOnChain.tsx`, `ledger.ts`, `RoundLife.tsx`, `marks.tsx`; test
`src/components/chain/ledger.test.ts`.

**Produces:** `ledgerAnswer(r: LedgerRound, clients?: readonly Pick<LedgerClient, "client_id" |
"state">[]): string`.

- [ ] Tests for `ledgerAnswer`: "Round 29 closed, 4 clients lost 400 DLORA"; one client "Round 3 closed,
  client-04 lost 100 DLORA"; "Round 3 closed without a slash"; open "Round 3: reveals". One test with
  `burned` "200.000000000000000002": the API sends decimal text, so add with `tokenUnits`, never with
  `BigInt`; the first trial crashed on exactly this value.
- [ ] Not deployed: display "Nothing is on a chain yet" with `RoundLife`, lede "Six clients as an
  example. The chain keeps hashes and stake; the updates themselves never go there." The steps with
  `make chain`, `make bridge` and `make rehearse` stay in their panel.
- [ ] With the bridge: the chosen round on the display (9 of 12), the list of rounds at its right (3 of
  12), the chain's readings below. The evidence is the display's foot, on `surface-sunken`.
  Rehearsals keep the word "Simulated". Contracts without a bridge: today's layout, no display.
- [ ] `RoundLife`: the firewall's row is the line, solid, 2 px. An allowed mark is grey (D4).
- [ ] Commit `feat(console): the round's stake on the display`.

### Task 11: One display per page, documents and pictures

- [ ] Test: `/`, `/spectral`, `/model`, `/attacks`, `/live`, `/benchmarks`, `/policy` and `/chain` have
  exactly one `[data-display]`; `/clients`, `/audit` and `/studio` have none.
- [ ] Look at every page at 390, 768, 1280, 1440 and 1920 px wide with a v2 round, a v1 round and 60
  clients, and once in each state: loading, empty, failed. Fix what is wrong.
- [ ] `DESIGN_TOKENS.md`: the colour tables, computed contrasts, the line, 420 ms, passed marks grey.
  `POLISH_CHECKLIST.md`: rules 6 (20 px), 10, 13, 14, 17 and a new one: at most one display per page,
  its headline worked out from the data. `UI_GUIDE.md`: groups and pages. `DEVELOPMENT_PLAN.md` 2.1
  and 2.3: the palette was replaced once, because amber and red were 11.0 apart where 15 is needed.
- [ ] After the team has looked: `npm run e2e -- visual.spec.ts --update-snapshots` for the 20 pictures.
- [ ] `make docs-check` after committing. Commit `docs(ui): the display, the line and the new palette`.

## The prompt's own tests (its appendix A)

| Block | Here |
|---|---|
| Headlines | Kept; four sentences change (D5, D6, D7, and "No firewall judged this round") |
| The round on a display | Kept as written |
| Overview without a scored client; a session not read yet; the wall of a session | Kept as written |
| Clients on one spot | Dropped: `piles` does this and has its tests in `plotFrame.test.ts` |
| One display per page | Kept, with `/model` and `/live` added |

## Not part of this work

- Grafana's own look and the charts of recorded results.
- Dark mode, a second language, a phone layout beyond today's.
- Anything that would make a recorded result look better than it is.

## Done when

Every task is committed, every page has been seen at the five sizes, no page has two displays, the
2 px ink line appears only where the firewall's threshold or its verdict divides something, and the
checks of the global constraints have been run by the team or, if allowed, by the builder.

## Changelog

- 0.6.1 (2026-12-24): part 1.7 names the two faults of the API that the tests found.
- 0.6.0 (2026-12-24): every suite run; the faults it found and what changed (1.7).
- 0.5.0 (2026-12-24): third pass: every page at five sizes and in every state; Studio presets and Audit log built.
- 0.4.0 (2026-12-24): midnight frame; built in the console, tests written but not run.
- 0.3.0 (2026-12-24): new look after studying published design work: white panels, one blue, brighter colours for marks;
  the dark display is gone.
- 0.2.0 (2026-12-24): second design pass: every display drawn; Benchmarks, Policy, Live nodes, Chain, Model, Spectral and
  sign-in refined, with exact values and tests; faults found by building it.
- 0.1.0 (2026-12-24): review of the redesign prompt and first version of the plan.
