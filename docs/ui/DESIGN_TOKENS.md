---
title: Design tokens
status: living
owner: Waqar
version: 2.1.2
last_updated: 2026-12-23
applies_to: v1.0.0-rc.1
---

# Design tokens

The console has **one light theme**. There is no dark mode, no theme switch and no
`prefers-color-scheme` rule. All colours, type sizes, spacing and radii come from one file,
`delora-dashboard/src/design/tokens.css`, with the values set by the PRODUCTION ADDENDUM.
Tailwind's default palette, radii, shadows and type scale are cleared there, so a class that is not
a token (for example `text-red-500`) does nothing.

The raw values are `--ds-*` CSS custom properties on `:root`. Charts and the 3D view read them
with `tokenValue()` (`src/design/tokens.ts`). The `@theme inline` block maps each one onto a
Tailwind utility (`bg-canvas`, `text-ink-muted`, `border-border-strong`, and so on).

## Colour

| Token (utility) | Value | Used for |
|---|---|---|
| `canvas` | `#F5F6F8` | page background |
| `surface` | `#FFFFFF` | panels, drawers, popovers, chart and 3D backgrounds |
| `surface-sunken` | `#EEF0F3` | row hover, code blocks, progress track, the Simulated treatment |
| `border` | `#DDE1E6` | panel borders, row dividers, chart gridlines |
| `border-strong` | `#C3C9D1` | the Simulated dashed outline, 3D grid centre lines |
| `ink` | `#141A23` | body text, the largest eigenvalue bar, the first chart series |
| `ink-muted` | `#4B5563` | secondary text, breadcrumbs, axes and axis labels |
| `ink-subtle` | `#6B7280` | tertiary text, **14 px and up, on `surface` (white) only** |
| `accent` | `#1D4ED8` | links, focus ring, primary button, selection |
| `accent-hover` | `#1E40AF` | hover of links and the primary button |
| `accent-weak` | `#E8EEFC` | selected table row |
| `allow` on `allow-bg` | `#157F3D` on `#E7F5EC` | verdict Allowed; status Pass |
| `quarantine` on `quarantine-bg` | `#A15C07` on `#FDF3E1` | verdict Quarantined; warnings |
| `block` on `block-bg` | `#B42318` on `#FDECEA` | verdict Blocked; status Missed; form errors |
| `reject` on `reject-bg` | `#475467` on `#F0F2F5` | verdict Rejected |

There is no purple and no colour of its own for simulated data.

### Simulated

Simulated data is marked neutrally, never with a colour: `ink` text on `surface-sunken`, a 1 px
dashed `border-strong` outline, and the word **Simulated** (`SimulatedTag`). The same treatment is
used by the simulated `Banner` tone ("Simulator run", "Fast preview (synthetic lab run)", "Lab run", "Chain
simulation mode") and by the top bar when the selected run is simulated. The simulated-chain
watermark is `ink` at 10% opacity.

### Verdicts

Verdict colours are reserved for verdicts (and pass/fail status, always with an icon and a word).
A verdict is never shown by colour alone: it always has its icon and its word (`VerdictBadge`), and
in the cluster views its shape.

| Verdict | Word | Icon (lucide) | 3D shape | 2D mark |
|---|---|---|---|---|
| ALLOW | Allowed | CircleCheck | sphere | circle |
| QUARANTINE | Quarantined | OctagonPause | octahedron | diamond |
| BLOCK | Blocked | OctagonX | cube | square |
| REJECT | Rejected | FileX | tetrahedron | triangle |

The 3D marks are flat and unlit (`meshBasicMaterial`, no tone mapping), so every mark is exactly its
verdict token: no lighting, fog, glow or ambient tint changes it.

### Charts

- Series that are not verdicts use, in order, `ink`, `accent`, then the slate tints `ink-muted` and
  `ink-subtle` (`useChartColors().series`), always with a dash pattern or a marker shape as well.
- Verdict colours appear only when the series is a verdict (per-client statistic, cluster views).
- Gridlines use `border`; axes and labels use `ink-muted` at 12 px; threshold lines are `ink`,
  dashed.
- Backgrounds are `surface`.
- Values are named at the mark (the end of a line, the threshold line, the largest bar). A legend is
  used only where that is not possible.
- Charts are drawn by our own components in `src/components/charts/`. Each has a table view.
- In Studio drawings a solid shape was excluded and a hollow one was merged.

### Contrast

`src/design/tokens.test.ts` parses `tokens.css`, checks that every value is exactly the addendum's,
and checks every text pair at 4.5:1 or more and every graphic pair at 3:1 or more. Computed ratios
for the main pairs:

| Foreground / background | Ratio |
|---|---|
| ink / surface, canvas, surface-sunken | 17.47, 16.16, 15.31 |
| ink-muted / surface, canvas, surface-sunken | 7.56, 6.99, 6.62 |
| ink-subtle / surface | 4.83 |
| ink-subtle / canvas | **4.47: below AA, so not used on canvas or surface-sunken** |
| accent / surface, canvas, accent-weak | 6.70, 6.20, 5.77 |
| surface / accent, accent-hover (button text) | 6.70, 8.72 |
| ink / accent-weak (selected row) | 15.03 |
| allow / allow-bg (badge), surface | 4.52, 5.08 |
| quarantine / quarantine-bg (badge), surface | 4.71, 5.19 |
| block / block-bg (badge), surface | 5.75, 6.57 |
| reject / reject-bg (badge), surface | 6.85, 7.69 |

Two rules follow from the numbers:

- Verdict-coloured text on `accent-weak` falls below AA (allow on accent-weak is 4.37). Text that
  is not a verdict stays `ink`: axe found the policy "Active" status in green on a selected row
  during I-25, and it is now `ink`. Badges are safe because they carry their own background.
- Do not lower a token's contrast with `opacity` (axe found exactly that on the phase stepper in
  I-24).

## Type

IBM Plex Sans (400, 500, 600) for text and IBM Plex Mono (400, 500) for ids, hashes and numbers.
The fonts are bundled (`@fontsource`), so the console makes no request to a font CDN. Tabular
figures are on for the whole page.

| Utility | Size / line height | Used for |
|---|---|---|
| `text-xs` | 12 / 16 px | breadcrumbs, table headers, captions, sources, help text |
| `text-sm` | 13 / 20 px | controls, dense tables |
| `text-base` | 14 / 20 px | body (the default), page descriptions |
| `text-md` | 16 / 24 px | panel titles |
| `text-lg` | 20 / 28 px | section headings |
| `text-xl` | 24 / 32 px | page titles, stat values |
| `text-2xl` | 32 / 40 px | reserved for one number that stands alone |

Headings are 600. At 20 px and above they use `tracking-heading` (-0.01em).

## Spacing, size, radius, shadow

| Token | Value | Note |
|---|---|---|
| `--spacing` | 4 px | the grid: `p-1` = 4 px, `p-6` = 24 px; check alignment with Shift+G (dev only) |
| control heights | 32 px (sm, `h-8`) / 36 px (md, `h-9`) | the only control heights; icon-only buttons are square |
| icon sizes | 16 px in controls (`size-4`), 20 px in navigation and empty states (`size-5`) | |
| `radius-sm` / `radius-md` / `radius-lg` | 4 / 6 / 8 px | controls / panels and popovers / dialogs |
| panel | 16 px padding, 16 px 600 title, no line under the header | 24 px between panels |
| `spacing-topbar` | 48 px | top telemetry bar |
| `spacing-nav` / `spacing-nav-collapsed` | 224 / 56 px | side navigation |
| `spacing-row` / `spacing-row-compact` | 36 / 28 px | table rows (comfortable / compact) |
| `container-page` | 1440 px | page content width |
| `shadow-overlay` | `0 4px 16px rgba(20,26,35,.08)` | popovers, drawers and dialogs only |

Borders separate surfaces; nothing else has a shadow.

## Focus and motion

Every focusable element gets a 2 px `accent` outline with a 2 px offset (`:focus-visible`).
The letters of a palette command that match the search are underlined in `ink` (`::highlight(match)`),
not coloured: the accent stays for what is selected or can be followed.
Things that open move for 140 to 160 ms. `prefers-reduced-motion: reduce` turns off transitions,
endless animations, the one-second highlight of new live events and the 3D view's glide. While another round loads, the round before it stays on
screen at full contrast and a 2 px line runs under the top bar.

## Banned, and how it is enforced

No purple, no gradients (including subtle ones), glows, glass, neon, animated backgrounds, emoji,
sparkle icons, hero sections, marketing copy, nested cards (the `Panel` primitive warns in
development when nested) or heavy shadows. No dark mode.

`scripts/check-single-theme.ts` runs in `npm run lint` (so in CI) and fails on a purple hex value
(hue 255-335°, saturation 20% or more), the words purple, violet, fuchsia or magenta, the word
"gradient" or a Tailwind gradient utility, a `data-theme` attribute, a Tailwind `dark:` variant or a
`prefers-color-scheme` rule anywhere in `src/` (tests and fixtures excluded) or `index.html`. It also
fails on glass and glow classes, sparkle, wand, robot and brain icons, emoji, "AI-powered" labels and
marketing words. Facts are joined with words or commas, not with middle dots. Its own tests are in `scripts/check-single-theme.test.ts`.

## Changelog

- 2.1.2 (2026-12-23): underline for matching letters in the command palette.
- 2.1.1 (2026-12-23): reduced motion also stops endless animations and the 3D view's glide.
- 2.1.0 (2026-12-23): border under panel headers removed; `ink` before `accent` in charts; shapes of the drawings; wording
  rules and the wider guard (refinement Phase 1).
- 2.0.1 (2026-12-17): banner title renamed to "Fast preview (synthetic lab run)".
- 2.0.0 (2026-12-11): one light theme with the PRODUCTION ADDENDUM tokens (I-25): dark theme,
  theme switch and the purple simulated colour removed; neutral Simulated treatment; chart and 3D
  rules; control heights 32/36; CI guard.
- 1.0.0 (2026-12-11): first version (I-17, contrast table and opacity note from I-24).
