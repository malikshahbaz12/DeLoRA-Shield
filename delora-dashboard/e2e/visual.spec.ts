/**
 * Visual regression (I-25): every page, one theme, at 1440x900 and 1920x1080, on a finished,
 * recorded run (stable numbers). The 3D view is GPU dependent, so Spectral is captured in its 2D
 * view. Regions that change on their own are masked: the top bar (live state, run picker), local
 * times, live events, request ids and the Quick run job panels. Update baselines with
 * `npm run e2e -- visual.spec.ts --update-snapshots` after an intended design change, and review
 * every changed image before committing it.
 */
import { expect, test, type Page } from "@playwright/test";

import { PINNED } from "./helpers.js";

const SHOTS = [
  ["overview", `/?${PINNED}`],
  ["spectral-2d", `/spectral?${PINNED}&view=2d`],
  ["clients", `/clients?${PINNED}`],
  ["attacks", `/attacks?${PINNED}`],
  ["studio-quick", `/studio?${PINNED}&mode=quick`],
  ["benchmarks", `/benchmarks?${PINNED}`],
  ["audit", `/audit?${PINNED}`],
  ["policy", `/policy?${PINNED}&version=0.3.0&compare=0.2.0`],
  ["chain", `/chain?${PINNED}`],
  ["settings", `/settings?${PINNED}`],
] as const;

const VIEWPORTS = [
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
] as const;

function masks(page: Page) {
  return [
    page.getByRole("banner"),
    page.locator("[title*='UTC']"),
    page.getByRole("region", { name: "Live events" }),
    page.getByRole("region", { name: "Run", exact: true }),
    page.getByRole("region", { name: "Runs", exact: true }),
    page.getByText(/^Request id/),
  ];
}

for (const vp of VIEWPORTS) {
  for (const [name, url] of SHOTS) {
    const size = `${String(vp.width)}x${String(vp.height)}`;
    test(`${name} at ${size} looks as approved`, async ({ page }) => {
      await page.setViewportSize(vp);
      // The panel of the last quick run is as tall as the run it shows: here there never was one.
      await page.route(/\/api\/v1\/lab\/jobs(\?|$)/, async (route) => {
        const answer = await route.fetch();
        const jobs = (await answer.json()) as object;
        await route.fulfill({ response: answer, json: { ...jobs, items: [], running: null } });
      });
      await page.goto(url, { waitUntil: "networkidle" });
      await expect(page.locator("main h1")).toBeVisible();
      await expect(page).toHaveScreenshot(`${name}-${size}.png`, {
        maxDiffPixelRatio: 0.01,
        mask: masks(page),
        maskColor: "#afbac9", // border-strong: masked regions read as neutral blocks
        animations: "disabled",
      });
    });
  }
}
