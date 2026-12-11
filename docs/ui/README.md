---
title: Operations console (delora-dashboard)
status: living
owner: Shahbaz
version: 0.2.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Operations console (`delora-dashboard`)

The dashboard is Tier 4 of DeLoRA-Shield. It is read-only. Every number it shows comes from a
response of the [Read API](../architecture/API.md), which in turn reads run artifacts (ADR-008).
It never reads `runs/` directly.

It has nine pages: Overview, Spectral, Clients, Detection Lab, Benchmarks, Audit log, Policy,
Chain and ledger, and Settings. What each page shows, and how to read it, is in the
[UI guide](UI_GUIDE.md).

| Document | Contents |
|---|---|
| [UI_GUIDE](UI_GUIDE.md) | every page: what it shows, controls, URL parameters, empty and error states |
| [DESIGN_TOKENS](DESIGN_TOKENS.md) | colours, type, spacing, verdict colours and shapes, chart palette |
| [ACCESSIBILITY](ACCESSIBILITY.md) | WCAG 2.2 AA targets, keyboard map, how it is tested |
| [CHAIN_VIEW](CHAIN_VIEW.md) | the Chain and ledger page: modes, RPC, contracts, events |
| [PERFORMANCE](PERFORMANCE.md) | budgets and measured numbers |
| [Demo runbook](../process/DEMO_RUNBOOK.md) | a 15-minute walk-through |

## Run it

Requirements: Node 22 LTS or newer (pinned in `delora-dashboard/.nvmrc`), plus the Python
environment from [ENVIRONMENT](../process/ENVIRONMENT.md).

```bash
make dashboard-install   # npm ci, locked versions
make dev                 # API on http://127.0.0.1:8000 and dashboard on http://127.0.0.1:5173
```

`make dev` starts both processes, and Ctrl-C stops both. To run them separately, use `make api` and
`npm --prefix delora-dashboard run dev`.

| Command | What it does |
|---|---|
| `make api-types` | regenerate `src/api/schema.d.ts` from `delora-api/openapi.json` (run after `make openapi`) |
| `make api-types-check` | fail if `schema.d.ts` is stale (CI runs this) |
| `make dashboard-lint` | ESLint (strict type-checked, react-hooks, jsx-a11y), Prettier, the rendered-literal check, tsc |
| `make dashboard-test` | Vitest unit tests against recorded fixtures |
| `make dashboard-build` | production build into `delora-dashboard/dist` |
| `make dashboard-e2e` | Playwright against the real API and `vite preview` (first run: `npx playwright install chromium`) |
| `make fixtures` | record fresh fixtures from a running API |
| `npm --prefix delora-dashboard run screenshots` | capture every page in both themes into `docs/ui/screenshots/` (needs `make dev`) |

## Environment variables

| Variable | Default | Used by |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | base URL of the API (build time), the fixture recorder and Playwright |
| `VITE_CHAIN_RPC_URL` | none; `http://127.0.0.1:8545` when the API reports an Anvil chain | JSON-RPC endpoint the Chain page reads with viem (build time); see [CHAIN_VIEW](CHAIN_VIEW.md) |
| `DELORA_LAB_ENABLED` | unset | API side: `1` enables the Detection Lab; without it the Lab page shows how to enable it |

The dev server (5173) and the preview server (4173) are both in the API's default CORS list
(`DELORA_API_CORS_ORIGINS`). If you serve the dashboard from another origin, add it there.

## How data flows

- **Types:** generated only, `src/api/schema.d.ts` (openapi-typescript). Never edit them by hand.
- **Client:** `src/api/client.ts` uses openapi-fetch. A failed request becomes an `ApiError`, parsed
  from RFC 9457 problem+json. It carries the status, the problem slug and the API's request id.
  If the API is unreachable, the error has status 0 and its message says "Start it with make api".
- **Hooks:** `src/api/queries.ts` has one TanStack Query hook per endpoint. Components read data
  only through these hooks. The stale time of each hook is documented at the top of that file:
  system 30 s, rounds and clients 10 s, results and policies 5 min.
- **State:** URL parameters hold page state (`exp`, `round`, `client`, filters, views), so every
  view can be linked. There is no global store. Only the theme, the collapsed side navigation and row density use localStorage.
- **Live updates:** `src/api/events.ts` holds one WebSocket to `/api/v1/events`. Each event
  invalidates the queries of its type; a sequence gap or a `resync` event invalidates everything.
  The socket reconnects with capped exponential backoff and the top bar shows Live, Reconnecting
  or Offline.

## Fixtures (unit tests)

Unit tests never contain invented numbers. They use responses recorded from the real API:

```bash
make api                     # terminal 1
make fixtures                # terminal 2; default run e2_detection--backdoor-r0_4-a0_5-s0, first round
npm --prefix delora-dashboard run record-fixtures -- --exp <id> --round <round-id>   # another run
```

`scripts/record-fixtures.ts` saves each response to `src/test/fixtures/<name>.json`: the status,
the headers the UI reads, and the body unchanged. `_meta.json` records when and from which run.
Error answers are recorded too, for example the 403 when the lab is disabled and the 404 for an
unknown round.

MSW (`src/test/msw/`) serves each fixture for its exact method, path and query. Any other request
fails the test. The real API is never contacted, even when it is running.

The recorder replaces every fixture on each run. Some answers need a differently configured API,
so they have their own flags:

| Flag | Records | API to start for it |
|---|---|---|
| `--lab` | Detection Lab writes: create, 409 conflict, cancel, a finished job, and the WebSocket events of a real lab job | the main API with `DELORA_LAB_ENABLED=1` |
| `--api-no-lab <url>` | the 403 `lab-disabled` answer | a second API without `DELORA_LAB_ENABLED` |
| `--api-chain <url>` | chain status for a local Anvil deployment | an API with `DELORA_API_CHAIN_RPC_URL`, `DELORA_API_CHAIN_CONTRACTS` set |
| `--api-chain-simulated <url>` | chain status in simulated mode | an API with `DELORA_CHAIN_SIMULATED=1` |

Fixtures that answer the same request as a default fixture (the 403, the 409, the chain variants)
are opt-in: a test enables one with `server.use(fixtureHandler("<name>"))`. WebSocket fixtures
(`events-*.json`) hold the recorded event frames and are replayed by `src/api/events.test.ts`.

## End-to-end tests

`make dashboard-e2e` builds the dashboard, serves it with `vite preview` on :4173 and runs
Playwright against the real API (an API already on :8000 is reused locally).

| Spec | Checks |
|---|---|
| `routes.spec.ts` | every route in light and dark: renders, no console errors, no failed requests, no axe violations (WCAG 2.2 AA tags) |
| `flows.spec.ts` | tiles to Clients, Spectral 3D and 2D with the drawer, a real Detection Lab run (or the disabled panel), audit paging, theme toggle |
| `keyboard.spec.ts` | skip link, Tab order with a visible focus ring, Escape closes drawers |
| `visual.spec.ts` | screenshot comparison of four views in both themes; baselines in `e2e/__screenshots__/` (`--update-snapshots` after an intended change) |
| `perf.spec.ts` | the budgets in [PERFORMANCE](PERFORMANCE.md); writes `perf-results/perf.json` |

## Rules enforced by tooling

| Rule | Enforced by |
|---|---|
| No numeric literal rendered from `src/` outside `src/test/` (ADR-008) | `scripts/check-no-literals.ts`, part of `npm run lint` |
| Types come from the generated schema only | `npm run api-types:check` in CI |
| One lazy chunk and one error boundary per route | `src/app/router.tsx`, `src/app/router.test.tsx` |
| Strict TypeScript (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) | `tsconfig.app.json` |

## Layout

```
delora-dashboard/
  src/api/          client.ts, queries.ts, events.ts (WebSocket), schema.d.ts (generated)
  src/app/          App, router (lazy routes and error boundaries), routes.ts, Layout, provenance
  src/pages/        one module per route
  src/components/   shell, round, charts, spectral (2D and 3D), clients, lab, benchmarks,
                    policy, chain, settings, shared
  src/design/       tokens.css (Tailwind v4 @theme), primitives (Radix wrappers)
  src/lib/          formatting, verdict and reason vocabularies, milestones, storage
  src/test/         setup, MSW handlers, recorded fixtures
  scripts/          record-fixtures.ts, check-no-literals.ts, screenshots.ts
  e2e/              Playwright specs and visual baselines
```

The earlier prototype dashboard was moved unchanged to `legacy/delora-dashboard-v0/` (see
[legacy/README](../../legacy/README.md)). It is not maintained, and its displayed numbers were never
measured.

## Changelog

- 0.2.0 (2026-12-11): I-17..I-24: design system, all nine pages, live events, Detection Lab,
  chain reads, e2e suites (axe, keyboard, visual, performance), documentation.
- 0.1.0 (2026-12-11): I-16 foundation: scaffold, API layer, routes, tooling, fixtures, CI job.
