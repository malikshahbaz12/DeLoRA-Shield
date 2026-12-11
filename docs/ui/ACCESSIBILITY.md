---
title: Accessibility
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Accessibility

The console targets WCAG 2.2 level AA. This page says what is checked automatically, what was
checked by hand, and the known limits.

## Checked automatically

| Check | Where | What fails it |
|---|---|---|
| axe-core, WCAG 2.0/2.1/2.2 A and AA rules | `e2e/routes.spec.ts`: all 9 routes, light and dark (18 runs) | any violation |
| Token contrast (text 4.5:1, graphics 3:1) | `src/design/tokens.test.ts`, both themes | any pair below its ratio |
| Skip link is the first Tab stop and moves focus to `<main>` | `e2e/keyboard.spec.ts` | focus elsewhere |
| Every navigation item reachable with Tab, focus ring visible on every stop | `e2e/keyboard.spec.ts` | an unreachable item, or a stop with no outline |
| Drawer closes with Escape and the URL is cleaned | `e2e/keyboard.spec.ts` | dialog stays open |
| jsx-a11y (strict) lint rules | `npm run lint` | any finding not justified in place |

Run them with `make dashboard-e2e` (the API must be running, or Playwright starts it) and
`make dashboard-lint`.

## How the UI meets the main criteria

- **Not colour alone (1.4.1).** A verdict is always colour, icon and word. In the cluster views it
  is also a shape. Chart series have their own dash pattern and a legend.
- **Text alternatives (1.1.1).** Every chart has a "Table view" with the same values, a caption
  and a source line. The 3D view has a "View as table" link and an equivalent 2D scatter whose
  points are buttons with labels such as "client-07, Quarantined".
- **Keyboard (2.1.1, 2.1.2).** Tables are ARIA grids with roving focus: arrow keys, Home/End,
  Page Up/Down, Enter to open, Escape to close. The 3D view (`role="application"`) takes arrow keys
  to orbit and +/- to zoom; Tab always leaves it, so focus is never trapped.
- **Focus visible (2.4.7, 2.4.11).** A 2 px accent outline with a 2 px offset on every focusable
  element, checked on every Tab stop by the keyboard test.
- **Status messages (4.1.3).** Live events, the filtered row count and form errors use live
  regions or `role="alert"`.
- **Motion (2.3.3).** `prefers-reduced-motion` turns off transitions and the new-event highlight.
  The 3D view never rotates by itself.
- **Forms (3.3.1, 3.3.2).** Detection Lab fields have visible labels, hints and errors tied with
  `aria-describedby`, and the form refuses values the API would refuse.

## Found and fixed in I-24

- The phase stepper drew phases that arrive in M4/M5 with `opacity: 0.7` on top of the muted
  colour, which fell below 4.5:1. axe flagged it on Overview and Spectral in both themes. The
  opacity was removed; the phase stays distinguishable by its dashed icon and its label.

## Known limits

- The 3D canvas itself is not readable by screen readers. Its content is fully available in the
  2D scatter and on the Clients page.
- Hover tooltips on chart marks are also reachable from the table view, not by focusing a bar.
- Automated checks cover what axe can detect. A full manual screen-reader pass (NVDA, VoiceOver)
  has not been done yet.

## Changelog

- 1.0.0 (2026-12-11): first version (I-24).
