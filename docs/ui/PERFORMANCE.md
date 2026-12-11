---
title: Console performance
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Console performance

Budgets for the operations console and what was measured against them. The measurements come
from `delora-dashboard/e2e/perf.spec.ts`, which runs against the production build (`vite
preview`) and the real API, and writes `delora-dashboard/perf-results/perf.json`.

```bash
cd delora-dashboard
npx playwright test perf.spec.ts    # starts or reuses the API on :8000 and preview on :4173
cat perf-results/perf.json
```

## Budgets and measurements

Measured on 2026-12-11 (09:57 UTC run) on the development laptop (Intel i5-8250U, 4 cores),
headless Chromium from Playwright 1.66.

| Budget | Target | Measured | Status |
|---|---|---|---|
| JavaScript loaded by the first route (`/`), gzip | under 300 kB | 176,078 B in 18 files | Pass |
| Overview: stat tiles show live numbers after navigation start (median of 5 loads) | under 1 s | 249 ms (samples 388, 187, 223, 282, 249 ms) | Pass |
| 3D cluster view at 60 clients: frame time while orbiting (120 frames) | reported, no target | median 18.4 ms, p95 27.1 ms | Measured |

### 3D cluster view at 60 clients

This test opens the 60-client E-5 round (`e5_scaling--none-n60-a0_5-s0`, from `make scaling`)
and skips without it. It orbits the camera with the keyboard for 120 frames and records the time
between frames.

The renderer in this run was SwiftShader ("ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device
(Subzero)), SwiftShader driver)"): WebGL in software, on the CPU. A browser on a GPU should be
faster; that has not been measured. A median of 18.4 ms is about 54 frames per second.

Frame times vary between runs on the same machine; an earlier run the same day measured median
25.5 ms, p95 36.4 ms.

## What keeps the first route small

- Every route is its own lazy chunk (`src/app/router.tsx`); the first route loads only the shell
  and Overview.
- Overview draws its scree preview as plain SVG (`ScreePreview.tsx`) instead of Recharts. Before
  this change the first route loaded 297.5 kB gzip, just under the budget; after it, 176 kB.
- The 3D view (three.js, React Three Fiber, drei; about 238 kB gzip) is a separate lazy chunk,
  loaded only when the Spectral page shows the 3D view and WebGL is available.
- viem is bundled only with the Chain page.

## How the 3D view stays cheap

- One instanced mesh per verdict, not one mesh per client.
- `frameloop="demand"`: a frame is drawn only when the camera moves or data changes.
- Ground-truth rings face the camera only while it moves.

## Changelog

- 1.0.0 (2026-12-11): budgets, first measurements (I-24).
