---
title: Design tokens
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Design tokens

All colours, type sizes, spacing and radii in the console come from one file,
`delora-dashboard/src/design/tokens.css`. Tailwind's default palette, radii, shadows and type scale
are cleared there, so a class that is not a token (for example `text-red-500`) does nothing.

The raw values are `--ds-*` CSS custom properties. The theme switches at runtime by setting
`data-theme="dark"` on `<html>`. The `@theme inline` block maps each raw value onto a Tailwind
utility (`bg-surface`, `text-muted`, `border-border`, and so on).

## Colour

| Token (utility) | Light | Dark | Used for |
|---|---|---|---|
| `bg` | `#f8fafc` | `#0b1120` | page background |
| `surface` | `#ffffff` | `#111827` | panels, drawers, popovers |
| `surface-muted` | `#f1f5f9` | `#1e293b` | hover rows, code blocks, progress track |
| `border` | `#e2e8f0` | `#334155` | panel borders, grid lines |
| `text` | `#0f172a` | `#e2e8f0` | body text; the largest eigenvalue bar |
| `muted` | `#475569` | `#94a3b8` | secondary text, axes, other eigenvalue bars |
| `accent` | `#1d4ed8` | `#60a5fa` | links, focus ring, primary button, selection ring |
| `allow` / `allow-bg` | `#15803d` / `#dcfce7` | `#4ade80` / `#052e16` | verdict Allowed; status Pass |
| `quarantine` / `quarantine-bg` | `#b45309` / `#fef3c7` | `#fbbf24` / `#451a03` | verdict Quarantined |
| `block` / `block-bg` | `#b91c1c` / `#fee2e2` | `#f87171` / `#450a0a` | verdict Blocked; status Missed; form errors |
| `reject` / `reject-bg` | `#475569` / `#f1f5f9` | `#94a3b8` / `#1e293b` | verdict Rejected |
| `simulated` | `#7c3aed` | `#a78bfa` | "Simulated run", "Lab run" and "Simulated chain" markers |

Verdict colours are reserved for verdicts and gate status. A verdict is never shown by colour alone:
it always has its icon and its word (`VerdictBadge`), and in the cluster views its shape.

| Verdict | Word | Icon (lucide) | 3D shape | 2D mark |
|---|---|---|---|---|
| ALLOW | Allowed | CircleCheck | sphere | circle |
| QUARANTINE | Quarantined | OctagonPause | octahedron | diamond |
| BLOCK | Blocked | OctagonX | cube | square |
| REJECT | Rejected | FileX | tetrahedron | triangle |

### Contrast

`src/design/tokens.test.ts` parses `tokens.css` and checks every text pair at 4.5:1 or more and
every graphic pair at 3:1 or more, in both themes. These are the computed ratios for the main pairs:

| Foreground / background | Light | Dark |
|---|---|---|
| text / surface | 17.85 | 14.39 |
| muted / surface | 7.58 | 6.92 |
| muted / surface-muted | 6.92 | 5.71 |
| accent / surface | 6.70 | 6.98 |
| allow / surface | 5.02 | 10.18 |
| allow / allow-bg (badge) | 4.57 | 8.55 |
| quarantine / surface | 5.02 | 10.63 |
| quarantine / quarantine-bg (badge) | 4.51 | 8.97 |
| block / surface | 6.47 | 6.41 |
| block / block-bg (badge) | 5.30 | 5.84 |
| reject / reject-bg (badge) | 6.92 | 5.71 |
| simulated / surface | 5.70 | 6.52 |

Do not lower a token's contrast with `opacity`: axe found exactly that on the phase stepper during
I-24 (the "Arrives in M4/M5" phases), and it was fixed by removing the opacity.

## Type

IBM Plex Sans for text and IBM Plex Mono for ids, hashes and numbers in tables. The fonts are
bundled (`@fontsource`), so the console makes no request to a font CDN.

| Utility | Size / line height | Used for |
|---|---|---|
| `text-xs` | 12 / 16 px | captions, sources, help text |
| `text-sm` | 13 / 20 px | tables, controls |
| `text-base` | 14 / 20 px | body (the default) |
| `text-md` | 16 / 24 px | panel titles |
| `text-lg` | 20 / 28 px | page titles |
| `text-xl` | 24 / 32 px | stat values |

Numbers use `.tabular` (tabular figures) so columns line up.

## Spacing, radius, layout

| Token | Value | Note |
|---|---|---|
| `--spacing` | 4 px | the grid: `p-1` = 4 px, `p-6` = 24 px |
| `radius-sm` / `radius-md` | 4 / 6 px | controls / panels |
| `spacing-topbar` | 48 px | top telemetry bar |
| `spacing-nav` / `spacing-nav-collapsed` | 224 / 56 px | side navigation |
| `spacing-row` / `spacing-row-compact` | 36 / 28 px | table rows (comfortable / compact) |
| `container-page` | 1440 px | page content width |
| `shadow-popover` | one soft shadow | popovers, drawers only |

## Focus and motion

Every focusable element gets a 2 px `accent` outline with a 2 px offset (`:focus-visible`).
`prefers-reduced-motion: reduce` turns off transitions and the one-second highlight of new live
events.

## Banned

No gradients, glows, emoji, sparkle icons, hero sections, marketing copy, nested cards (the `Panel`
primitive warns in development when nested) or heavy shadows.

## Changelog

- 1.0.0 (2026-12-11): first version (I-17, contrast table and opacity note from I-24).
