---
title: Design tokens
status: living
owner: Waqar
version: 2.4.0
last_updated: 2026-12-30
applies_to: v1.0.0-rc.1
---

# Design tokens

The console has **one light theme**. There is no dark mode, no theme switch and no
`prefers-color-scheme` rule. All colours, type sizes, spacing and radii come from one file,
`delora-dashboard/src/design/tokens.css`, in one scheme since 2026-12-24: a midnight
frame around white panels, one blue, and amber for what the firewall took out. It replaces the values
of the PRODUCTION ADDENDUM, at the team's wish.
Tailwind's default palette, radii, shadows and type scale are cleared there, so a class that is not
a token (for example `text-red-500`) does nothing.

The raw values are `--ds-*` CSS custom properties on `:root`. Charts and the 3D view read them
with `tokenValue()` (`src/design/tokens.ts`). The `@theme inline` block maps each one onto a
Tailwind utility (`bg-canvas`, `text-ink-muted`, `border-border-strong`, and so on).

## Colour

| Token (utility) | Value | Used for |
|---|---|---|
| `canvas` | `#F7F8FA` | page background |
| `surface` | `#FFFFFF` | panels, drawers, popovers, chart and 3D backgrounds |
| `surface-sunken` | `#F3F5F8` | row hover, code blocks, progress track, the Simulated treatment |
| `border` | `#E3E7ED` | panel borders, row dividers, chart gridlines |
| `border-strong` | `#AFBAC9` | the Simulated dashed outline, 3D grid centre lines |
| `ink` | `#0B1836` | body text, the largest eigenvalue bar, the first chart series |
| `ink-muted` | `#465064` | secondary text, breadcrumbs, axes and axis labels |
| `ink-subtle` | `#667085` | tertiary text, quiet marks, control outlines |
| `accent` | `#1550C8` | links, focus ring, primary button, selection |
| `accent-hover` | `#0F3F9F` | hover of links and the primary button |
| `accent-weak` | `#EAF1FE` | selected table row |
| `allow` on `allow-bg` | `#0B7A5B` on `#E6F5EF` | verdict Allowed; status Pass |
| `quarantine` on `quarantine-bg` | `#995C00` on `#FEF3DC` | verdict Quarantined; warnings |
| `block` on `block-bg` | `#A20B2C` on `#FDECEE` | verdict Blocked; status Missed; form errors |
| `reject` on `reject-bg` | `#4C566A` on `#EFF1F5` | verdict Rejected |
| `allow-mark` | `#16A37A` | Allowed as a dot or bar |
| `quarantine-mark` | `#D97B00` | Quarantined as a dot, bar or line |
| `block-mark` | `#D92D45` | Blocked as a dot, bar or line |
| `reject-mark` | `#667085` | Rejected as a dot or bar |
| `placeholder` | `#D5DBE4` | the grey that stands in for content on its way |

`fill-`, `stroke-` and `bg-` of a verdict use its mark; `text-` and `border-` use the darker value for
words. A colour dark enough to read as text looks muddy as a bar, so each verdict has both.

There is no purple and no colour of its own for simulated data.

### The frame

The side navigation and the left half of the sign-in page stand on midnight. The class `frame` gives
the same token names other values there, so components inside need no second set of classes.

| Token inside `frame` | Value | Contrast on the frame |
|---|---|---|
| `surface` | `#0B1836` | |
| `surface-sunken` | `#14244A` | |
| `border`, `border-strong` | `#22345F`, `#4A5F92` | |
| `ink` | `#FFFFFF` | 17.53 |
| `ink-muted` | `#B4C1DE` | 9.70 |
| `ink-subtle` | `#8D9DC4` | 6.47 |
| `accent` | `#9CC2FF` | 9.66 |
| `quarantine-mark` | `#FFB224` | 9.72 |

The open page's entry (`nav-here`) has the page's own ground and runs out of the frame at the right:
the page begins in the navigation. Nothing else is dark. The logo's cut-off piece is amber, because it
is what the firewall took out. The tab icon and the printed Studio report use the same values.

### The firewall's line

A solid 2 px `ink` line means one thing: the firewall's threshold, or the wall between merged and
stopped. Other targets and dividers are 1 px. An update that passed is grey in a drawing; colour
appears where the firewall acted.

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
- Gridlines use `border`; axes and labels use `ink-muted` at 12 px; the firewall's
  threshold is a solid 2 px `ink` line, any other target 1 px.
- Backgrounds are `surface`.
- Values are named at the mark (the end of a line, the threshold line, the largest bar). A legend is
  used only where that is not possible.
- Charts are drawn by our own components in `src/components/charts/`. Each has a table view.
- In Studio drawings a solid shape was excluded and a hollow one was merged.

### Contrast

`src/design/tokens.test.ts` parses `tokens.css`, checks that every value is exactly the one above,
and checks every text pair at 4.5:1 or more and every graphic pair at 3:1 or more. Computed ratios
for the main pairs:

| Foreground / background | Ratio |
|---|---|
| ink / surface, canvas, surface-sunken | 17.53, 16.49, 16.05 |
| ink-muted / surface, canvas, surface-sunken | 8.10, 7.62, 7.42 |
| ink-subtle / surface, canvas, surface-sunken | 4.97, 4.68, 4.55 |
| accent / surface, canvas, accent-weak | 6.97, 6.56, 6.14 |
| surface / accent, accent-hover (button text) | 6.97, 9.41 |
| ink / accent-weak (selected row) | 15.45 |
| allow / allow-bg (badge), surface | 4.73, 5.32 |
| quarantine / quarantine-bg (badge), surface | 4.91, 5.40 |
| block / block-bg (badge), surface | 7.03, 8.01 |
| reject / reject-bg (badge), surface | 6.52, 7.38 |
| allow, quarantine, block, reject marks / surface | 3.20, 3.10, 4.76, 4.97 |
| placeholder / surface; at the pale end of its breath | 1.39; 1.17 (decoration: a screen reader hears "Loading") |

Two rules:

- Text that is not a verdict stays `ink`, also on a selected row: axe found the policy "Active" status
  in green there during I-25.
- Do not lower a token's contrast with `opacity` (axe found exactly that on the phase stepper in
  I-24).

### High contrast

When the reader's system sets a contrast theme (`forced-colors: active`), the names take the system's colours. This is not
a second theme of ours: no value is chosen here, and there is no switch.

| Tokens | System colour |
|---|---|
| `canvas`, `surface`, `surface-sunken`, `accent-weak`, grounds of the badges | `Canvas` |
| `ink`, `ink-muted`, `ink-subtle`, verdicts and their marks | `CanvasText` |
| `border`, `border-strong`, `placeholder` | `GrayText` |
| `accent`, `accent-hover` | `Highlight`; links `LinkText` |

- A chart or a mark needs no rule of its own as long as it uses the names. A bar made of a page element uses one of the
  `bg-…` classes, or an inline `background`: the browser would paint any other ground away.
- What is chosen is filled (`Highlight`, words `HighlightText`). A tile that holds bars of two greys gets the class
  `with-marks`: it keeps its ground and has a frame. The empty part of a progress bar has the class `track`.
- `tokenValue()` answers with digits also here, because the 3D view cannot read the names of system colours.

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
| `radius-sm` / `radius-md` / `radius-lg` | 4 / 6 / 8 px | controls / popovers / panels and dialogs |
| panel | 16 px padding, 16 px 600 title, no line under the header | 24 px between panels |
| `spacing-topbar` | 48 px | top telemetry bar |
| `spacing-nav` / `spacing-nav-collapsed` | 224 / 56 px | side navigation |
| `spacing-row` / `spacing-row-compact` | 36 / 28 px | table rows (comfortable / compact) |
| `container-page` | 1440 px | page content width |
| `shadow-overlay` | `0 8px 24px rgb(14 22 38 / 0.1)` | popovers, drawers and dialogs only |

Borders separate surfaces; nothing else has a shadow.

## Focus and motion

Every focusable element gets a 2 px `accent` outline with a 2 px offset (`:focus-visible`).
The letters of a palette command that match the search are underlined in `ink` (`::highlight(match)`),
not coloured: the accent stays for what is selected or can be followed.
Things that open move for 140 to 160 ms; a node of a Studio session crosses the wall in 420 ms, so that
the eye can follow it. `prefers-reduced-motion: reduce` takes away (it does not shorten) transitions,
animations, the one-second highlight of new live events and the 3D view's glide. While another round loads, the round before it stays on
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

- 2.4.0 (2026-12-30): the system's colours in high contrast (Q-15).
- 2.3.0 (2026-12-30): the grey of a placeholder; reduced motion takes movements away (Q-13).
- 2.2.1 (2026-12-24): 420 ms for a node that crosses the wall.
- 2.2.0 (2026-12-24): new colour scheme: midnight frame, white panels, one blue, marks beside words for the verdicts, the firewall's line.
- 2.1.2 (2026-12-23): underline for matching letters in the command palette.
- 2.1.1 (2026-12-23): reduced motion also stops endless animations and the 3D view's glide.
- 2.1.0 (2026-12-23): border under panel headers removed; `ink` before `accent` in charts; shapes of the drawings; wording
  rules and the wider guard (refinement Phase 1).
- 2.0.1 (2026-12-17): banner title renamed to "Fast preview (synthetic lab run)".
- 2.0.0 (2026-12-11): one light theme with the PRODUCTION ADDENDUM tokens (I-25): dark theme,
  theme switch and the purple simulated colour removed; neutral Simulated treatment; chart and 3D
  rules; control heights 32/36; CI guard.
- 1.0.0 (2026-12-11): first version (I-17, contrast table and opacity note from I-24).
