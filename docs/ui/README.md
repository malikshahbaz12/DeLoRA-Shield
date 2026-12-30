---
title: Operations console (delora-dashboard)
status: living
owner: Shahbaz
version: 0.12.4
last_updated: 2026-12-30
applies_to: v0.5.0
---

# Operations console (`delora-dashboard`)

The dashboard is Tier 4 of DeLoRA-Shield. Every number it shows comes from a response of the
[Read API](../architecture/API.md), which in turn reads run artifacts (ADR-008). It never reads
`runs/` directly. Its only writes are Studio scenarios and sessions and Quick runs, which are simulated
runs through the real firewall, labelled as such, and live runs, whose updates come from programs on
other computers.

Its pages, by the job they serve: Overview, Spectral, Clients, Attack monitor and Model (the round),
Studio with the former Detection Lab as its Quick run tab, Live nodes and Benchmarks (experiments), Audit log, Policy
and Chain and ledger (evidence), Settings, Users, User activity and System (the console). What each
page shows, and how to read it, is in the [UI guide](UI_GUIDE.md).

| Document | Contents |
|---|---|
| [UI_GUIDE](UI_GUIDE.md) | every page: what it shows, controls, URL parameters, empty and error states |
| [DESIGN_TOKENS](DESIGN_TOKENS.md) | the single theme: colours, type, spacing, verdict colours and shapes, chart palette |
| [POLISH_CHECKLIST](POLISH_CHECKLIST.md) | visual rules every page must meet, with a page-by-page review grid |
| [ACCESSIBILITY](ACCESSIBILITY.md) | WCAG 2.2 AA targets, keyboard map, how it is tested |
| [CHAIN_VIEW](CHAIN_VIEW.md) | the Chain and ledger page: rounds on the chain, evidence, modes, RPC, events |
| [PERFORMANCE](PERFORMANCE.md) | budgets and measured numbers |
| [Demo runbook](../process/DEMO_RUNBOOK.md) | a 15-minute walk-through |

## Run it

Requirements: Node 22 LTS or newer (pinned in `delora-dashboard/.nvmrc`), plus the Python
environment from [ENVIRONMENT](../process/ENVIRONMENT.md).

```bash
make dashboard-install   # npm ci, locked versions
make dev                 # API on :8000, the job worker, and the dashboard on http://127.0.0.1:5173
```

`make dev` starts all three processes, and Ctrl-C stops them. To run them separately, use `make api`,
`make worker` and `npm --prefix delora-dashboard run dev`. Detection Lab jobs wait in the queue
until a worker runs; the Lab page says so when none is online.

| Command | What it does |
|---|---|
| `make api-types` | regenerate `src/api/schema.d.ts` from `delora-api/openapi.json` (run after `make openapi`) |
| `make api-types-check` | fail if `schema.d.ts` is stale (CI runs this) |
| `make dashboard-lint` | ESLint (strict type-checked, react-hooks, jsx-a11y), Prettier, the rendered-literal check, the single-theme check, tsc |
| `make dashboard-test` | Vitest unit tests against recorded fixtures |
| `make dashboard-build` | production build into `delora-dashboard/dist` |
| `make dashboard-e2e` | Playwright against the real API and `vite preview` (first run: `npx playwright install chromium firefox`; one browser only: `npx playwright test --project=chromium`) |
| `make fixtures` | record fresh fixtures from a running API |
| `npm --prefix delora-dashboard run screenshots` | capture every page (one theme, 1440×900) into `docs/ui/screenshots/` (needs `make dev`) |

## Environment variables

| Variable | Default | Used by |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | base URL of the API (build time), the fixture recorder and Playwright |
| `VITE_CHAIN_RPC_URL` | none; `http://127.0.0.1:8545` when the API reports an Anvil chain | JSON-RPC endpoint the Chain page reads with viem (build time); see [CHAIN_VIEW](CHAIN_VIEW.md) |
| `DELORA_LAB_ENABLED` | unset | API side: `1` enables the Studio and its Quick run; without it the Studio shows how to enable it |
| `DELORA_LIVE_ENABLED` | unset | API side: `1` enables Live nodes ([LIVE_NODES](../ops/LIVE_NODES.md)); without it the page shows how to enable it |

Server mode (I-33) needs the console and the API on one origin: build with `VITE_API_URL=/` and
serve both behind one reverse proxy. For a local check, `DELORA_PROXY_API=http://127.0.0.1:8013
npm run preview` forwards `/api` (and the events WebSocket) to a server-mode API. The production
build puts the console's CSP (`config/csp.ts`: `script-src 'self'`, `connect-src` the API and RPC
origins) in a `<meta>` tag, and `vite preview` sends it as a header with `frame-ancestors 'none'`;
a reverse proxy must send the same header (`consoleHeaders()`).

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
  view can be linked. There is no global store. localStorage holds only what a reader set for the
  console itself: the collapsed navigation, table views, single-key shortcuts and the last view of a
  page. The palette's recent items live in sessionStorage and end with the tab or the sign-out.
- **The run on screen** has one source, `src/app/useShellRun.ts`: the URL, or on a Studio page the
  session, scenario or comparison itself. The top bar, the round keys, the palette and the links of
  the navigation read it. A change that the console makes by itself (the default run, the newest
  round) waits until the router stands still (`useRouterAtRest.ts`), so it never overtakes a click.
- **Live updates:** `src/api/events.ts` holds one WebSocket to `/api/v1/events`. Each event
  invalidates the queries of its type; a sequence gap or a `resync` event invalidates everything.
  The socket reconnects with capped exponential backoff and the top bar shows Live, Reconnecting
  or Offline.

## Fixtures (unit tests)

Unit tests never contain invented numbers. They use responses recorded from the real API:

```bash
make api                     # terminal 1
make worker                  # terminal 2; runs the lab jobs that --lab records
make fixtures                # terminal 3; default run e2_detection--backdoor-r0_4-a0_5-s0, first round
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
| `--again <names>` | the recorded GET requests of these fixtures again, for answers that gained a field, e.g. `--again results,audit`; every other fixture stays | the main API |
| `--get "<name>=<path>"` | one more GET answer under a new name, e.g. `--get "policy-0.6.0=/api/v1/policies/0.6.0"` | the main API |
| `--only-chain <rpc url>` | the answers of a local chain, for the Chain page | a running `anvil` and Foundry |
| `--lab` | Detection Lab writes: create, 409 conflict, cancel, a finished job, and the WebSocket events of a real lab job | the main API with `DELORA_LAB_ENABLED=1` |
| `--studio` | Studio: presets, scenario CRUD, node edits (warnings, a 422 range rejection), and a full synthetic session in which an 8-node ring joins a 12-node network at round 3, with its WebSocket events, rounds, scoreboard, timeline and projection; I-32: a scenario export, import and re-import (dry runs, a 422 file), a synthetic comparison of the four arms, a baseline arm's session, rounds, scoreboard and timeline, and a refused roster edit on an arm (409 `comparison-arm`) | the main API with `DELORA_LAB_ENABLED=1` and a worker; `--only-studio` records only these |
| `--api-no-worker <url>` | capabilities with no worker online | a lab-enabled API on its own `DATABASE_URL`, with no worker |
| `--api-no-lab <url>` | the 403 `lab-disabled` answer | a second API without `DELORA_LAB_ENABLED` |
| `--api-chain <url>` | chain status for a local Anvil deployment | an API with `DELORA_API_CHAIN_RPC_URL`, `DELORA_API_CHAIN_CONTRACTS` set |
| `--api-chain-simulated <url>` | chain status in simulated mode | an API with `DELORA_CHAIN_SIMULATED=1` |
| `--api-server <url>` (`--server-admin <name>`) | I-33 accounts: `/auth/me` signed out and for each role (Admin, Viewer, Analyst, Operator; the recorder creates the three users), a failed sign-in, a 401 and a 403, users, user actions, preferences, a refused weak password | a server-mode API with an Admin made by `delora-admin create-user`; the password comes from `DELORA_RECORD_PASSWORD`, never the command line; `--only-auth` records only these |
| `--only-ops` (`--api-no-worker <url>`) | I-34: `readyz`, `admin-system` (also recorded by a full run), and `readyz-no-worker` (503) from an API with no worker; keeps the other fixtures | the main API with a worker |
| `--api-interrupt <url> --interrupt-worker-pid <pid>` | a real interrupted job (the recorder sends that worker SIGTERM during a real-mode run), its retry (202) and a second retry (409), and capabilities with no worker online | a lab-enabled API on its own `DATABASE_URL`, with one worker (the pid) |

Fixtures that answer the same request as a default fixture (the 403, the 409s, the chain variants,
`capabilities-no-worker`, `studio-import`, `studio-import-dry`, `studio-import-invalid`, the
`auth-me-*` role variants, `readyz-no-worker`, `experiments-unauthenticated`, `studio-create-forbidden`)
and those of the ledger (`*-ledger*`, `chain-round*`, `chain-slashes`, recorded with `--get` from an API
beside a local chain and a bridge) are opt-in: a test enables one with `server.use(fixtureHandler("<name>"))`. WebSocket fixtures
(`events-*.json`) hold the recorded event frames and are replayed by `src/api/events.test.ts`.

## End-to-end tests

`make dashboard-e2e` builds the dashboard, serves it with `vite preview` on :4173 and runs
Playwright against the real API and a job worker, started together with the Studio enabled. An API already on :8000 is reused locally; run `make worker` beside it.

Chromium runs every spec. Firefox, which has another engine, runs those that show a reader the way: `routes`, `pages`,
`links`, `frame`, `keyboard`, `studio`, `auth` and `security`. Pictures, drawings, high contrast and times are measured in
Chromium only. Safari (WebKit) is not tested.

| Spec | Checks |
|---|---|
| `routes.spec.ts` | every route: renders with its breadcrumb, nothing in the browser's log ([three known messages](PERFORMANCE.md) apart), nothing that the security rule stops, no failed requests, no axe violations (WCAG 2.2 AA tags) |
| `flows.spec.ts` | tiles to Clients, Spectral 3D and 2D with the drawer, a real Studio Quick run (or the disabled panel), audit paging, one theme with no theme switch, no movement with reduced motion |
| `studio.spec.ts` | I-30 acceptance: a 20-node scenario with a 40% Sybil ring built through the UI in under 60 s; I-31 acceptance: an 8-node ring added at round 3 of a 12-node network is quarantined, from the UI, in under 2 min, and its report opens with every hash; I-32: a comparison started from the builder finishes with identical inputs (checked), four arms and one shared y-axis across the small multiples |
| `fit.spec.ts` | names of 120 characters and nodes of 48 at 390, 768, 1024 and 1440 px: no page too wide, no text over another, room round every control |
| `loading.spec.ts` | the mark is drawn before the code arrives; nothing jumps while a page loads, and no page is wider than its window for a moment |
| `keyboard.spec.ts` | skip link, Tab order with a visible focus ring, Escape closes drawers |
| `command.spec.ts` | the palette and the shortcuts help: axe, the marked letters, runs told apart at 360 px, the runbook's path from the keyboard |
| `frame.spec.ts` | every page fits a window of 320, 640 and 1024 px; the top bar stands on the page's edges from 1024 to 1920 px; status panel, navigation drawer, any run opened in under five seconds, a session's own run |
| `links.spec.ts` | every kind of old link (27), among them `/lab`, a client, a filter, an audit line and a later page of the audit log, opens what it named |
| `demo.spec.ts` | from a recorded run to a ring that joins a running network, without a mouse |
| `attacks.spec.ts` | the Attack monitor with and without ground truth, filled round by round by a session |
| `chain.spec.ts` | the ledger on recorded answers: widths, keyboard, axe, the stake in the Attack monitor. The live test (a round judged and settled while the page is open) runs only beside contracts and a bridge that takes new runs, for example `make up WITH=chain` with `E2E_BASE_URL=http://localhost:8080` |
| `visual.spec.ts` | screenshot comparison of every page at 1440×900 and 1920×1080; baselines in `e2e/__screenshots__/` (`--update-snapshots` after an intended change, then review each image) |
| `security.spec.ts` | I-33: the console's CSP and security headers; an injected inline script and an inline event handler are blocked |
| `auth.spec.ts` | I-33 (skipped unless `DELORA_PROXY_API` and `E2E_ADMIN_PASSWORD` are set): sign-in, a wrong password, cookie `HttpOnly` and `SameSite=Lax`, the Users and User activity pages, sign-out ends the session |
| `contrast.spec.ts` | high contrast: ten pages in a dark and a light theme of the system lose nothing that is drawn; what is chosen or disabled can be told |
| `live.spec.ts` | skipped unless `E2E_LIVE_RUNS` names a scratch copy of `runs/` that the API reads: new rounds and audit lines written to disk appear by themselves, a slow API does not hold the page back, an older round stays, Pause holds the page. Run it alone, because a new newest run changes what the other tests open |
| `perf.spec.ts` | runs after all others; the budgets in [PERFORMANCE](PERFORMANCE.md); writes `perf-results/perf.json` |

## Rules enforced by tooling

| Rule | Enforced by |
|---|---|
| No numeric literal rendered from `src/` outside `src/test/` (ADR-008) | `scripts/check-no-literals.ts`, part of `npm run lint` |
| One light theme: no purple, no gradients, no `data-theme`, `dark:` or `prefers-color-scheme` | `scripts/check-single-theme.ts`, part of `npm run lint` |
| Every library that the code names is in `package.json`; the forms take `z` from `src/lib/zod.ts` | `src/app/imports.test.ts` |
| Types come from the generated schema only | `npm run api-types:check` in CI |
| One lazy chunk and one error boundary per route | `src/app/router.tsx`, `src/app/router.test.tsx` |
| Strict TypeScript (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) | `tsconfig.app.json` |

## Layout

```
delora-dashboard/
  src/api/          client.ts, queries.ts, events.ts (WebSocket), schema.d.ts (generated)
  src/app/          App, router (lazy routes and error boundaries), routes.ts, Layout, provenance
  src/pages/        one module per route
  src/components/   shell, round, charts, spectral (2D and 3D), clients, lab, studio, benchmarks,
                    policy, chain, settings, shared
  src/design/       tokens.css (one theme, Tailwind v4 @theme), tokens.ts, primitives (Radix wrappers)
  src/lib/          formatting, verdict and reason vocabularies, milestones, storage
  src/test/         setup, MSW handlers, recorded fixtures
  scripts/          record-fixtures.ts, check-no-literals.ts, screenshots.ts
  e2e/              Playwright specs and visual baselines
```

The earlier prototype dashboards were removed from the tree (P1 clean-up); they remain in git
history before that commit. Their displayed numbers were never measured and must not be quoted.

## Changelog

- 0.12.4 (2026-12-30): messages in the browser, imports (Q-16); Firefox (Q-18).
- 0.12.3 (2026-12-30): `contrast.spec.ts`.
- 0.12.2 (2026-12-30): `fit.spec.ts`.
- 0.12.1 (2026-12-30): `loading.spec.ts`.
- 0.12.0 (2026-12-24): `chain.spec.ts` and the recorded ledger (P5-14).
- 0.11.0 (2026-12-24): pages Model and Live nodes, the recorder's `--again`, `--get` and `--only-chain` (refinement Phases 3 and 4).
- 0.10.0 (2026-12-23): pages by job, one source for the run on screen, what the browser stores, the browser tests of
  refinement Phase 2.
- 0.9.1 (2026-12-23): browser tests for a slow API and for reduced motion.
- 0.9.0 (2026-12-23): own SVG charts, live browser test, timing tests as their own project.
- 0.8.1 (2026-12-17): prototype dashboards removed from the tree; pointer to git history.
- 0.8.0 (2026-12-13): I-34: System page, API and worker status in the top bar, `--only-ops`
  fixtures. The recorder replaces the recording machine's host name with `recording-host`
  (worker ids, the System page's host column), so no fixture names it.
- 0.7.0 (2026-12-12): I-33: sign-in page, role gating, Account menu, Users and User activity
  pages, `--api-server` fixtures, console CSP, `security.spec.ts`, `auth.spec.ts`.
- 0.6.0 (2026-12-12): I-32: comparison page, import dialog, report links; recorder fixtures for
  scenario files and comparisons; non-JSON fixture bodies are stored and served as text.
- 0.5.0 (2026-12-12): I-30, I-31: Studio pages, `--studio` recorder flags, `studio.spec.ts`.
- 0.4.0 (2026-12-11): I-27: `make dev` and the E2E servers include the job worker; the
  `capabilities` fixtures and the `--api-interrupt` recorder flag.
- 0.3.0 (2026-12-11): I-25 single theme, polish checklist, visual baselines at two sizes.
- 0.2.0 (2026-12-11): I-17..I-24: design system, all nine pages, live events, Detection Lab,
  chain reads, e2e suites (axe, keyboard, visual, performance), documentation.
- 0.1.0 (2026-12-11): I-16 foundation: scaffold, API layer, routes, tooling, fixtures, CI job.
