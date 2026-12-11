/**
 * Visual regression on a finished, recorded run (stable numbers). The 3D view is excluded (GPU
 * dependent); Spectral is captured in its 2D view. Update baselines with
 * `npm run e2e -- visual.spec.ts --update-snapshots` after an intended design change.
 */
import { expect, test } from "@playwright/test";

import { PINNED, setTheme } from "./helpers.js";

const SHOTS = [
  ["overview", `/?${PINNED}`],
  ["spectral-2d", `/spectral?${PINNED}&view=2d`],
  ["clients", `/clients?${PINNED}`],
  ["policy", `/policy?${PINNED}&version=0.3.0&compare=0.2.0`],
] as const;

for (const theme of ["light", "dark"] as const) {
  for (const [name, url] of SHOTS) {
    test(`${name} (${theme}) looks as approved`, async ({ page }) => {
      await setTheme(page, theme);
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(url, { waitUntil: "networkidle" });
      await expect(page.locator("main h1")).toBeVisible();
      await expect(page).toHaveScreenshot(`${name}-${theme}.png`, {
        maxDiffPixelRatio: 0.01,
        // Live connection state, local times and the run picker can differ between machines.
        mask: [page.getByRole("banner"), page.locator("[title*='UTC']")],
        animations: "disabled",
      });
    });
  }
}
