---
title: Polish checklist
status: living
owner: Waqar
version: 1.6.0
last_updated: 2026-12-30
applies_to: v1.0.0-rc.1
---

# Polish checklist

The visual rules every console page must meet (I-25). Both partners review each page against this
list before a release. Token values are in [DESIGN_TOKENS](DESIGN_TOKENS.md).

How to review a page: run `make dev`, open the page on the pinned run
(`?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000`) at 1440×900 and at 1920×1080, press
**Shift+G** to show the 4 px grid (development builds only), and go down the list. The Playwright
baselines in `delora-dashboard/e2e/__screenshots__/` show each page at both sizes.

## Rules

| # | Rule | Checked by |
|---|---|---|
| 1 | One light theme: no theme switch, no `data-theme`, no `dark:` classes, no `prefers-color-scheme` | `check-single-theme.ts` (lint, CI); `flows.spec.ts` |
| 2 | No purple anywhere; no gradients, glow, glass, neon or animated backgrounds | `check-single-theme.ts`; review |
| 3 | Simulated data uses the neutral treatment (dashed `border-strong` outline on `surface-sunken`, the word "Simulated"), never a colour | review |
| 4 | Page header: breadcrumb (12 px `ink-muted`) · title (24 px 600) · what the page answers (14 px `ink-muted`) · actions right-aligned, and below them the facts of the round · also on a page that was not found or failed | `PageHeader` is the only header; `routes.spec.ts` checks the breadcrumb |
| 5 | Panel header 16 px 600, no line under it (the table's own header line was a second one right below); panel padding 16 px | `Panel` primitive |
| 6 | 20 px between panels, 24 px where a page stacks whole sections | layout (`gap-5`, `space-y-5`); review |
| 7 | Tables: no zebra stripes; row hover `surface-sunken`; 1 px row dividers; numbers right-aligned in mono; headers 12 px 500, sentence case | `DataTable` primitive; review for the hand-built chart tables |
| 8 | Tables in panels run edge to edge; first and last cells line up with the panel title | `className="-mx-4"` on `DataTable`; review |
| 9 | Control heights 32 px (sm) or 36 px (md) only; icon-only buttons square | `Button`, `IconButton`, `Select`; review |
| 10 | Icons 16 px in controls and navigation, 20 px in empty states | review |
| 11 | Everything on the 4 px grid | Shift+G overlay; review |
| 12 | Empty states: a 20 px lucide icon, one sentence, at most one action; no illustrations | `EmptyState` primitive |
| 13 | Charts: background `surface`, gridlines `border`, axes and labels `ink-muted` 12 px; passed updates grey, stopped ones in their verdict's mark colour; the firewall's threshold is the only solid 2 px ink line | `useChartColors`, `FirewallLine`; review |
| 14 | 3D view: flat marks on `surface`, passed ones grey; no lighting tint, fog or glow | `ClusterCanvas3D`; review |
| 15 | Contrast WCAG 2.2 AA (text 4.5:1, graphics 3:1), on the page and on the frame | `tokens.test.ts`; axe in `routes.spec.ts` |
| 16 | One shadow, only on popovers, drawers and dialogs | tokens (`shadow-overlay` is the only shadow); review |
| 17 | Numbers side by side share one surface with hairlines (`StatStrip`), not one card each; on a display they are its foot | review |
| 18 | Every chart and number follows new data by itself; a failed refresh keeps the last data and says since when | `live.spec.ts`; `OverviewPage.test.tsx` |
| 19 | No generated look: no glass, glow, sparkle icons, emoji or slogans; facts joined with words, not middle dots | `check-single-theme.ts`; review |
| 20 | The page fits its window from 320 px: controls wrap, a wide table scrolls inside its panel | `frame.spec.ts` |
| 21 | At most one large panel (`Display`) per page; its headline is worked out from the data on screen and stays true while loading, after an error and for an empty round | `displays.test.tsx` |
| 22 | A placeholder has the rows, columns and height of what takes its place; what arrives late has its place from the start | `loading.spec.ts` |
| 23 | A name that people choose is cut at 32 characters in a table and whole on hover; in a title it breaks. A column for names has `meta: { name: true }` | `fit.spec.ts`; `table.test.tsx` |
| 24 | In high contrast nothing disappears: colours only by their names, a bar with a `bg-…` class, a chosen thing marked by more than a pale ground | `contrast.spec.ts` |

## Page by page

Tick a cell when the page meets every rule above at both viewport sizes. Note any exception under
the table with the rule number.

| Page | Route | Reviewed by Waqar | Reviewed by Shahbaz |
|---|---|---|---|
| Overview | `/` | [ ] | [ ] |
| Spectral (3D and 2D) | `/spectral` | [ ] | [ ] |
| Clients (with drawer) | `/clients` | [ ] | [ ] |
| Attack monitor | `/attacks` | [ ] | [ ] |
| Studio (Quick run: `/lab`) | `/studio` | [ ] | [ ] |
| Model | `/model` | [ ] | [ ] |
| Live nodes | `/live` | [ ] | [ ] |
| Benchmarks | `/benchmarks` | [ ] | [ ] |
| Audit log | `/audit` | [ ] | [ ] |
| Policy (with compare) | `/policy` | [ ] | [ ] |
| Chain and ledger | `/chain` | [ ] | [ ] |
| Settings (design reference) | `/settings` | [ ] | [ ] |
| Users, User activity, System | `/admin/*` | [ ] | [ ] |

### Known exceptions

- Clients scrolls sideways at 1440 px when the policy has attribution rules, because they add four
  columns. With the default columns every table fits.

## Found and fixed during the I-25 pass

- `Panel bodyClassName="p-0"` never removed the default padding (`cn` joins classes without
  merging), so every edge-to-edge table had double padding. `bodyClassName` now replaces the
  default.
- Icon-only buttons inherited the text button's horizontal padding, which squeezed their icons to a
  few pixels (visible on the top bar's previous/next round arrows). Icon buttons are now square
  with no padding.
- `ChartFrame` set `m-0` on its `<figure>`, which cancelled the spacing between stacked charts on
  Benchmarks.
- The policy "Active" status was green text and failed contrast on a selected row; it is `ink`.
- Eigenvalue axis labels overlapped at 20 clients; ticks now thin out when crowded.

## Changelog

- 1.6.0 (2026-12-30): rule 24, high contrast (Q-15).
- 1.5.0 (2026-12-30): rule 23: names that people choose.
- 1.4.0 (2026-12-30): rule 22: placeholders at the size of what follows.
- 1.3.0 (2026-12-24): rules for the headline panel, grey marks and the firewall's line; Model and Live nodes in the list.
- 1.2.1 (2026-12-24): navigation icons are 16 px.
- 1.2.0 (2026-12-23): rule 4 with the facts of the round, rule 20 (refinement Phase 2).
- 1.1.0 (2026-12-23): rule 5 without the header line, rules 17 to 19, Attack monitor and administration pages; wide
  tables fit at 1440 px (refinement Phase 1).
- 1.0.0 (2026-12-11): first version (I-25).
