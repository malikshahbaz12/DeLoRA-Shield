---
title: Accessibility
status: living
owner: Shahbaz
version: 1.10.1
last_updated: 2026-12-30
applies_to: v0.5.0
---

# Accessibility

The console targets WCAG 2.2 level AA. This page says what is checked automatically, what was
checked by hand, and the known limits.

## Checked automatically

`routes`, `frame` and `keyboard` below run in Chromium and in Firefox, the others in Chromium.

| Check | Where | What fails it |
|---|---|---|
| axe-core, WCAG 2.0/2.1/2.2 A and AA rules | `e2e/routes.spec.ts`: 12 pages (one theme since I-25) | any violation |
| Every page fits a window of 320, 640 and 1024 px (a 1280 px window at 400% is 320 px wide) | `e2e/frame.spec.ts`: all 17 pages | a page that scrolls sideways |
| Token contrast (text 4.5:1, graphics 3:1) | `src/design/tokens.test.ts`, the single theme | any pair below its ratio |
| High contrast (`forced-colors: active`), a dark and a light theme, ten pages: what is drawn in ordinary colours is still seen (words 4.5:1, marks and lines 3:1), and what is chosen or disabled can be told | `e2e/contrast.spec.ts`; `tokens.test.ts` | a line, bar or word that the reader's theme hides |
| Skip link is the first Tab stop and moves focus to `<main>` | `e2e/keyboard.spec.ts` | focus elsewhere |
| Nothing moves when the system asks for reduced motion: no transition, no endless animation, no glide of the 3D view | `e2e/flows.spec.ts`, `src/lib/motion.test.ts` | an animation that runs, or a view that moves on after the drag |
| Nothing jumps while a page loads: with every answer 0.6 s late, 16 pages shift by at most 0.05 (good is up to 0.1), and no page is ever wider than its window; both with and without reduced motion | `e2e/loading.spec.ts` | a page that pushes away what is being read |
| Whatever can be pressed is 24 px in size or has that much room (2.5.8), 19 pages at 390, 768, 1024 and 1440 px; no text lies over another, also with names of 120 characters | `e2e/fit.spec.ts` | a control that a finger or an unsteady hand misses |
| No focused control completely covered by the top bar, a fixed table head or column (2.4.11), 12 pages at 1440 and 1024 px, forwards and backwards | `e2e/keyboard.spec.ts` | a control that nobody can see |
| Every page has its own title (2.4.2), and a screen reader hears it when a link opens another page (4.1.3) | `usePageTitle.test.tsx`, `router.test.tsx`, `e2e/frame.spec.ts` | a missing or old name |
| Every navigation item reachable with Tab, focus ring visible on every stop | `e2e/keyboard.spec.ts` | an unreachable item, or a stop with no outline |
| Drawer closes with Escape, the URL is cleaned and the focus is back on its row (2.4.3) | `e2e/keyboard.spec.ts` | dialog stays open, or the focus is lost |
| Every dialog, drawer and the command palette gives the focus back to what opened it (2.4.3) | `src/design/primitives/returnFocus.test.tsx` | focus on the page's beginning |
| axe with the command palette open (and with an option active), with the shortcuts help open and with the run picker open | `e2e/command.spec.ts`, `e2e/frame.spec.ts` | any violation |
| The path of the DEMO_RUNBOOK driven from the keyboard alone, and once more from a recorded run to an attack that joins a running network | `e2e/command.spec.ts`, `e2e/demo.spec.ts` | a step that needs the mouse |
| Any run found and opened from the keyboard in under five seconds | `e2e/frame.spec.ts` | a slower or failed search |
| Every shortcut and palette command; shortcuts silent in text fields | `src/components/command/command.test.tsx` | a missing or misfiring command |
| jsx-a11y (strict) lint rules | `npm run lint` | any finding not justified in place |

Run them with `make dashboard-e2e` (the API must be running, or Playwright starts it) and
`make dashboard-lint`.

## How the UI meets the main criteria

- **Not colour alone (1.4.1).** A verdict is always colour, icon and word. In the cluster views it
  is also a shape. Chart series have their own dash pattern and a legend.
- **Contrast themes of the system.** With `forced-colors: active` (contrast themes in Windows) every colour
  name takes one of the system's colours, so charts, the 3D view and progress bars follow the reader's theme. What
  is chosen is filled with the system's colour for selected text, or framed with it; what is disabled is grey.
- **Text alternatives (1.1.1).** Every chart has a "Table view" with the same values, a caption
  and a source line. The 3D view has a "View as table" link and an equivalent 2D scatter whose
  points are buttons with labels such as "client-07, Quarantined".
- **Keyboard (2.1.1, 2.1.2).** Tables are ARIA grids with roving focus: arrow keys, Home/End,
  Page Up/Down, Enter to open, Escape to close. The 3D view (`role="application"`) takes arrow keys
  to orbit and +/- to zoom; Tab always leaves it, so focus is never trapped.
- **Reflow (1.4.10).** Every page works in a window of 320 px, which is also a 1280 px window
  enlarged to 400%. Controls wrap, words move under their label, and a wide table scrolls inside its
  own panel. Below 1024 px the navigation is a drawer; below 768 px the top bar takes two rows and
  scrolls away with the page.
- **Run picker (4.1.2).** An ARIA combobox that controls three listboxes: experiments, runs, rounds.
  The search box keeps the focus; Left and Right change the column. An option is named by exactly
  what it shows.
- **Command palette (4.1.2).** An ARIA combobox: the search box keeps focus, controls a listbox
  of grouped options and names the active one with `aria-activedescendant`; a polite status line
  says how many commands match. The matching letters are drawn as underlined by the browser, so the
  label stays one piece of text for a screen reader. Single-key shortcuts never fire while typing in
  a text field or in an open list, are
  listed in the "?" dialog, and can be turned off in Settings > Keyboard (2.1.4, Character Key
  Shortcuts); the palette's Ctrl/Cmd+K uses a modifier and stays on.
- **Multi-select and resizing (2.1.1).** Tables with selection set `aria-multiselectable`; Space,
  Shift+arrows and Ctrl+A select without a mouse. Column resize handles are focusable separators
  (`role="separator"` with value, Left/Right to resize, Enter to reset).
- **Notifications (4.1.3).** Toasts sit in a polite live region, never take focus, pause while
  the pointer is moved onto them or they hold focus, and each has a dismiss button. Dismissing one never
  makes the others stay. They never lie over the control that has the focus: they move above it (2.4.11).
  Errors that need action stay inline.
- **Focus visible (2.4.7, 2.4.11).** A 2 px accent outline with a 2 px offset on every focusable
  element, checked on every Tab stop by the keyboard test.
- **Status messages (4.1.3).** Live events, the filtered row count and form errors use live
  regions or `role="alert"`.
- **Motion (2.3.3).** `prefers-reduced-motion` turns off transitions, the new-event highlight and
  every endless animation (placeholders, spinners, the mark of a running job). The 3D view never
  rotates by itself, and with reduced motion it stops where the drag ends.
- **Forms (3.3.1, 3.3.2).** Detection Lab fields have visible labels, hints and errors tied with
  `aria-describedby`, and the form refuses values the API would refuse.

## Found and fixed in I-24

- The phase stepper drew phases that arrive in M4/M5 with `opacity: 0.7` on top of the muted
  colour, which fell below 4.5:1. axe flagged it on Overview and Spectral (then in both themes). The
  opacity was removed; the phase stays distinguishable by its dashed icon and its label.

## Found and fixed in I-25

- The policy "Active" status was green (`allow`) text; on a selected row (`accent-weak`) it measured
  below 4.5:1. axe flagged it on Policy. Status text that is not a verdict is now `ink`.
- `ink-subtle` measured 4.47:1 on `canvas`, just under AA, and was used on white only. Since the colours
  of 2026-12-24 it measures 4.68:1 there and 4.55:1 on `surface-sunken`.
- Icon-only buttons drew their icon at a few pixels (padding squeezed it). They are square now, so
  the 16 px icon and its 32/36 px target are both full size.

## Found and fixed in I-26

- Typing quickly into the Clients id search dropped characters: the box showed the URL's value,
  which updates a moment after each key. It now keeps its own text and follows the URL only when
  the URL changes from elsewhere (Clear filters, a saved view, Back). Found by the keyboard-only
  demo test.
- Opening a page with no run in its URL could restore the page's last view and then lose it to
  the default-run selection. The restore now happens before the shell mounts.

## Found and fixed in the refinement, Phase 2

- Tables, tabs, toolbars and the Studio builder forced a page to 640 px or more, and the top bar to
  903 px. At 320 px such a page scrolled sideways.
- The collapsed navigation had lost the mark of the current page and its styles (since I-25).
- Letters typed in an open list, which find an option there, also ran the console's shortcuts: "r"
  in "Fast preview" opened the runs, "g" then "o" left the page (since I-26).
- Quick presses of [ and ] or of the round buttons lost steps.
- In the palette a run that arrived while it was open could slip under the selection, so that Enter
  opened another run than the one read.

## Added in the refinement, Phases 3 and 4

- Figures share one pattern: a drawing with a table of the same values behind **Table**. The Model
  page's strands, the traces of the Attack monitor and of the Studio's timeline, and the intervals on
  Benchmarks follow it.
- A role is a ring (solid or dashed) with its word, an interval is written out beside its line, and the
  firewall's arm in a comparison is named in bold as well as drawn dark: none of them rests on colour.
- Choosing a round in the Studio's timeline works from the keyboard like the slider beside it.
- `/model`, `/live` and all changes to the Studio, System, Users, User activity and Settings passed the axe,
  keyboard and reflow tests on 2026-12-27. The sign-in page, and the page and dialog that set up the second
  factor, are checked with axe in `auth.spec.ts`, which needs a server.

## Known limits

- The 3D canvas itself is not readable by screen readers. Its content is fully available in the
  2D scatter and on the Clients page.
- Hover tooltips on chart marks are also reachable from the table view, not by focusing a bar.
- High contrast is tested with the two themes that Chromium imitates, not on Windows itself. After a change from one
  contrast theme to another the drawings of an open page take the new colours when the page is opened again.
- Automated checks cover what axe can detect. A full manual screen-reader pass (NVDA, VoiceOver)
  has not been done yet.

## Changelog

- 1.10.1 (2026-12-30): which checks run in Firefox too (Q-18).
- 1.10.0 (2026-12-30): high contrast, tested in two themes (Q-15).
- 1.9.0 (2026-12-30): the size of what can be pressed; tested on 19 pages (Q-14).
- 1.8.0 (2026-12-30): nothing jumps while a page loads; now tested (Q-13).
- 1.7.1 (2026-12-30): notices do not cover the control that has the focus (F56).
- 1.7.0 (2026-12-30): the focus returns to what opened a dialog, a drawer or the palette
- 1.6.0 (2026-12-29): Hidden focus, page titles and the announcement of a new page
- 1.5.2 (2026-12-27): the tests of the pages Model and Live nodes have run.
- 1.5.1 (2026-12-24): `ink-subtle` measured with the new colours.
- 1.5.0 (2026-12-24): pages Model and Live nodes; what has not been checked yet (refinement Phases 3 and 4).
- 1.4.0 (2026-12-23): reflow from 320 px, run picker, keys in open lists, new browser tests (refinement Phase 2).
- 1.3.0 (2026-12-23): reduced motion also stops endless animations and the 3D view's glide; now tested.
- 1.2.0 (2026-12-11): palette, shortcuts, toasts, multi-select and resize (I-26).
- 1.1.0 (2026-12-11): one theme (I-25); I-25 contrast findings.
- 1.0.0 (2026-12-11): first version (I-24).
