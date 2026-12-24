---
title: Console redesign, review and implementation plan
status: draft
owner: Waqar, Shahbaz
version: 0.1.0
last_updated: 2026-12-24
applies_to: v0.5.0-dev
---

# Console redesign: review and implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans to implement this
> plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the console one dark display per page with the page's answer, and draw the firewall's
threshold as one heavy line everywhere, without losing anything the console does today.

**Architecture:** New colour values and a `.on-display` scope that re-points the same tokens, so
every existing component works on both grounds. One new surface (`Display`), one new mark
(`FirewallLine`), and one headline function per page that works its sentence out from API data.

**Tech stack:** React 18, TypeScript, Tailwind CSS v4, SVG, Three.js / React Three Fiber. No new
library.

**Spec:** the team's redesign prompt of 2026-12-24 (not in the repository; its values that matter
are copied here). Where part 1 corrects the prompt, this plan is right.

For the two team members who decide on it and whoever builds it. Part 1 reviews the prompt, part 2
is the plan. **Status: waiting for the team's go-ahead. Nothing of it is in the console yet.**

## Part 1. Review of the prompt

### 1.1 Verdict

The idea is right and belongs to this project: a measuring instrument with a quiet body and one
display, and the threshold as the only heavy line. Colour starts at that line; what passed is grey.
It should be built, with the corrections below. The prompt was written against commit `ace6302`;
52 commits have followed, so parts of it are already done and others would undo newer work.

The review was made by reading every page against the prompt, by measuring the colours, and by
building nine views in a separate copy of the console on recorded runs: Overview, Spectral, Clients
with the drawer, Attack monitor, Model, a Studio session, a comparison, the frame and the phase
rail. They were looked at, not tested. Seven pictures at 1280, 1440 and 1920 px had no sideways
scrolling.

### 1.2 What was measured

Distance is OKLab × 100. The aim is 15 for normal sight and 8 for colour-deficient sight.

| Pair | Today | New, light | New, display |
|---|---|---|---|
| Quarantined and Blocked | 11.0 | 16.7 | 20.4 |
| the same, red-green colour blindness (lower value) | 3.8 | 11.3 | 15.8 |
| Allowed and Rejected | 17.1 | 12.8 | 12.8 |
| the same, red-green colour blindness (lower value) | 12.9 | 9.3 | 4.0 |

The prompt is right that amber and red are too close today, and its new pair fixes that. Every text
pair of the new palette has a contrast of at least 4.5:1 on both grounds; the lowest is 4.53.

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
| D11 | Links are only coloured | The new accent is too close to grey text (contrast 1.1 between them) | Links are underlined; navigation, buttons and tiles are not |
| D12 | Five navigation groups for 13 pages | Model and Live nodes came later | Model goes to "This round", Live nodes to "Experiments" |
| D13 | Tables belong on the body, but the attack matrix on the display | It contradicts itself | The whole matrix on the display: tried, and the ring reads as one block |
| D14 | Policy in one column | The version list would fall below the fold | Two columns stay; the rules go on the display at the right |
| D15 | A four-phase track on Chain | `RoundLife` is newer and explains more | `RoundLife` on the display |
| D16 | Says nothing about Model, Live nodes and the chain's ledger | They did not exist | Tasks 5, 9 and 10 |
| D17 | Allowed and Rejected | Too close for colour alone (4.0) | Values stay; they never stand side by side as colour only: grey dot against triangle, and both carry their word |

One light theme stays. The display is a surface with data on it, not a dark mode, and there is no
switch.

## Global constraints

- Only files under `delora-dashboard/` and `docs/` change. No API, engine, policy, contract or
  recorded result.
- Nothing disappears: every control, text, number, shortcut, link, `aria-label` and `data-testid`
  of today stays unless a task names it.
- At most one display per page. Its headline is an `h2`, comes from API data and is true while
  loading, after an error and for an empty round.
- The words `gradient`, `purple` and `dark:` fail the theme guard, even in a comment. No digits
  directly in JSX text. `cn` does not resolve conflicts: replace a class, never add a second one.
- Verdict is always colour, shape and word. `ink-subtle` is text on `surface` only.
- "Simulated" stays wherever it stands today.
- No new library. No tag, no branch, no force-push.
- Each task ends with `npm run lint && npm run typecheck`, and with `npm test` if the team allows
  running the console's tests for this work. Today: 762 unit tests in 70 files listed, 145 browser
  tests in 17 files. If tests may not run, the commit message says so.

### Colour values

| Token | Light | On the display |
|---|---|---|
| canvas | `#e4eaec` | |
| surface | `#ffffff` | `#0d2a35` (`display`) |
| surface-sunken | `#eef2f3` | `#143642` (`display-raised`) |
| border | `#d3dbde` | `#234c59` |
| border-strong | `#b3bfc4` | `#3d6674` |
| ink | `#10222a` | `#f3f8f9` |
| ink-muted | `#465a63` | `#aac2ca` |
| ink-subtle | `#64777f` | `#86a4ae` |
| accent | `#0a5380` | `#9ccff5` |
| accent-hover | `#083f62` | `ink` |
| accent-weak | `#d8e7f0` | `#1d465c` |
| allow, its ground | `#1a7a5e`, `#e3f4ec` | `#62e3b4`, raised |
| quarantine, its ground | `#9c6203`, `#fcf2da` | `#ffbf1f`, raised |
| block, its ground | `#99091f`, `#fbe9ea` | `#f67b7f`, raised |
| reject, its ground | `#475467`, `#eef2f3` | `#c3d0d6`, raised |

## Review focus

Each line has its test in the task named.

1. A passed score just under the threshold: its mark must not stand above the line (task 2).
2. A sleeper ring before it wakes: the headline must not speak of a failed defence (task 6).
3. A round with one update: "The one update was merged", not "All 1 updates were" (task 7).
4. A run nobody judged: no line, no wall and no claim about a firewall (tasks 5, 6 and 8).
5. Loading and failed answers: the headline stays true and the page keeps its height (tasks 3, 4, 7).

## Part 2. Tasks

New tests go into `src/pages/displays.test.tsx` unless a task names another file. Paths are relative
to `delora-dashboard/`.

### Task 1: Palette, display and surfaces

**Files:** create `src/design/primitives/Display.tsx`; modify `src/design/tokens.css`,
`src/design/tokens.ts`, `src/components/charts/useChartColors.ts`, `Panel.tsx`, `Button.tsx`,
`src/components/shared/StatTile.tsx`, `src/components/studio/RoleRing.tsx`,
`src/components/settings/Foundations.tsx`, `DesignReference.tsx`, `public/favicon.svg`; test
`src/design/tokens.test.ts`, `e2e/flows.spec.ts`.

**Produces:**
- `Display({ title, lede?, actions?, children?, foot?, className? })`: a `section` named by its `h2`.
- `useChartColors(ground: "surface" | "display" = "surface")`, same result type as today.
- `StatStrip({ …, onDisplay?: boolean })` replaces its `className` prop.

- [ ] Change the expected values in `tokens.test.ts` to the table above. Add the text pairs: every
  `ds-display-*` text and verdict colour on `ds-display` and `ds-display-raised`, plus `accent` and
  `ink` on `ds-display-accent-weak`. In `flows.spec.ts` the canvas becomes `rgb(228, 234, 236)`.
- [ ] Set the values. `.on-display` re-points the same `--ds-*` names to `--ds-display-*`. Page width
  1600 px. Base style for `a`: 1 px underline, 3 px offset; `no-underline` in `buttonClass`.
- [ ] `Display`: `rounded-lg`, header `px-6 pt-5`, title `text-2xl font-medium tracking-heading`,
  lede `max-w-[84ch] text-ink-muted`. `Panel` and `StatStrip`: `rounded-lg bg-surface`, no border. On
  a display the strip is square and its first tile has `pl-6`, so its name stands under the headline.
- [ ] `RoleRing` uses `var(--ds-ink)`, because `--color-ink` does not follow the scope.
- [ ] Design reference: the display colours as their own group (`onDisplay`), as a dark block.
- [ ] Tab icon: ground `#0d2a35`, bars white, the cut-off piece `#ffbf1f`.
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
  right (`data-testid="round-gauge"`) with `result.spectral_ratio`, the line and "The round 0.391".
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
- [ ] Navigation and top bar on the canvas, without borders. Current page: `bg-surface font-semibold`,
  icons 16 px. The drawer below 1024 px stays.
- [ ] Phase rail on one line, `whitespace-nowrap`. Unbuilt phases show mark and name; the reason stays
  in the tooltip and the accessible name. Checked at 1280 px: it fits.
- [ ] Overview: header, display (trace 256 px, foot = `VerdictBar` and today's tiles), rail, then
  clients at risk (8 of 12) beside spectrum and live events (4 of 12).
- [ ] Commit `feat(console): quiet frame, and Overview on the display`.

### Task 4: Spectral, Clients and the drawer

**Files:** modify `src/pages/SpectralPage.tsx`, `src/components/spectral/ClusterCanvas3D.tsx`,
`ClusterScatter2D.tsx`, `src/components/round/Stage1Rule.tsx`,
`src/components/clients/ClientDrawer.tsx`, `src/pages/ClientsPage.tsx`.

**Produces:** `spectralAnswer(result: { eigenvalues }): string`; `Stage1Rule` gains `bare?: boolean`.

- [ ] Tests: "One direction holds 14.2% of this round", "No spectrum was recorded for this round";
  after an error "This round could not be read"; `/clients` has no display on the page itself.
- [ ] Display: spectrum with the rule under it (4 of 12), clients in PCA space (8 of 12); lede
  `screeCaption`; actions are the camera buttons and 3D/2D. Below: rail, trace, verdict log.
- [ ] 3D and 2D: passed clients `ink-subtle`, stopped ones in their colour with a needle of the same
  colour; the legend says the same. Box, scales, `piles` and the keyboard stay.
- [ ] Drawer: the verdict, the flags, the deciding score at 32 px and its meaning stand in an
  `on-display` section named "Verdict". The score leaves "Why", so it is not said twice.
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
- [ ] First column `pl-6` and 8 px wider, so "(false-positive rate)" is not cut; last column `pr-6`.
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

These were not built in the trial copy; look at each before committing.

**Files:** modify `src/pages/BenchmarksPage.tsx`, `PolicyPage.tsx`,
`src/components/policy/RuleList.tsx`, `src/pages/LiveNodesPage.tsx`, `LoginPage.tsx`,
`StudioPage.tsx`, `AuditPage.tsx`.

**Produces:** `gatesAnswer(counts: { pass; missed; not_measured }, all: number): string`,
`liveAnswer(run: LiveRunDetail): string`.

- [ ] Tests: "5 of 7 targets met", "No target has been measured yet"; `liveAnswer` gives "3 of 5 nodes
  have sent their update" while a round is open and "The run has finished" at the end.
- [ ] Benchmarks: gate table on the display, today's three tiles as its foot, intervals and key kept.
  A missed target stays exactly as visible as a met one.
- [ ] Policy: title "Policy 0.3.0", the rules at 16 px on the display, "Compare with" as its action;
  the version list stays at the left, parameters below.
- [ ] Live nodes: the run's readings on a display under `liveAnswer`; the table stays in a panel. No
  role rings, because nobody knows a real node's role. The minimum number of nodes is never drawn as
  the firewall's line.
- [ ] Sign-in: from `lg` two halves; left the project's mark cut by the line, `aria-hidden`; right the
  form as it is.
- [ ] Studio: from 1400 px the presets become a compact list beside the scenarios. Audit log: the date
  and the hash muted, no group rows. Both without a display.
- [ ] Commit `feat(console): Benchmarks, Policy, Live nodes and sign-in on the display`.

### Task 10: Chain and ledger

**Files:** modify `src/pages/ChainPage.tsx`, `src/components/chain/LedgerPanels.tsx`, `ledger.ts`,
`RoundLife.tsx`; test `src/components/chain/ledger.test.ts`.

**Produces:** `ledgerAnswer(r: LedgerRound): string`.

- [ ] Tests for `ledgerAnswer`: a closed round with a slash names the client and the amount ("Round 3
  closed, client-04 lost 400 DLORA"; more than one: "…, 2 clients lost 800 DLORA"); without one "Round
  3 closed without a slash"; open: its phase from `standing(r).word`.
- [ ] Not deployed: display "Nothing is on a chain yet" with `RoundLife`, lede "Six clients as an
  example. The chain keeps hashes and stake; the updates themselves never go there." The steps with
  `make chain`, `make bridge` and `make rehearse` stay in their panel.
- [ ] With the bridge: the chosen round stands on the display, the list of rounds beside it.
  Rehearsals keep the word "Simulated". Contracts without a bridge: today's layout, no display.
- [ ] `RoundLife`: the firewall's row is the line, solid.
- [ ] Commit `feat(console): the round's stake on the display`.

### Task 11: One display per page, documents and pictures

- [ ] Test: `/`, `/spectral`, `/model`, `/attacks`, `/benchmarks`, `/policy` and `/chain` have exactly
  one `.on-display`; `/clients`, `/audit` and `/studio` have none.
- [ ] Look at every page at 1280×720, 1440×900 and 1920×1080 with a v2 round, a v1 round and 60
  clients, and once in each state: loading, empty, failed. Fix what is wrong.
- [ ] `DESIGN_TOKENS.md`: both colour tables, computed contrasts, the line, 420 ms, passed marks grey.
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
| One display per page | Kept, with `/model` added |

## Not part of this work

- The printed Studio report: its colours are written in the API (`studio/report.py`). It will keep
  the old palette until a separate change.
- Dark mode, a second language, a phone layout beyond today's.
- Anything that would make a recorded result look better than it is.

## Done when

Every task is committed, every page has been seen at the three sizes, no page has two displays, the
2 px ink line appears only where the firewall's threshold or its verdict divides something, and the
checks of the global constraints have been run by the team or, if allowed, by the builder.

## Changelog

- 0.1.0 (2026-12-24): review of the redesign prompt and first version of the plan.
