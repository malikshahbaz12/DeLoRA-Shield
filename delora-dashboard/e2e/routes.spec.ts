/**
 * Every route (one theme): renders its heading from live API data, writes nothing into the browser's
 * log, no axe violations.
 */
import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import {
  API_URL,
  collectErrors,
  expectNoAxeViolations,
  KNOWN_WARNINGS,
  PAGES,
  PINNED,
} from "./helpers.js";

for (const [path, title] of PAGES) {
  test(`${path} renders and passes axe`, async ({ page }) => {
    const errors = collectErrors(page);
    await page.goto(`${path}?${PINNED}`);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(title);
    await expectNoAxeViolations(page);
    expect(errors).toEqual([]);
  });
}

test("a warning in the browser's log counts, one of a named library does not", async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto(`/policy?${PINNED}`, { waitUntil: "networkidle" });
  await page.evaluate(() => {
    console.warn("something of ours");
    console.info("a leftover");
    console.warn("THREE.Clock: This module has been deprecated. Please use THREE.Timer instead.");
  });
  await expect.poll(() => errors).toEqual(["warning: something of ours", "info: a leftover"]);

  // A new version of the library may no longer write it: look, and take it off the list.
  const { dependencies } = JSON.parse(
    readFileSync(new URL("../package.json", import.meta.url), "utf8"),
  ) as { dependencies: Record<string, string> };
  for (const { library, version } of KNOWN_WARNINGS)
    if (library !== null) expect(dependencies[library], library).toBe(version);
});

test("settings shows the live API version", async ({ page, request }) => {
  const system = (await (await request.get(`${API_URL}/api/v1/system`)).json()) as {
    api_version: string;
  };
  await page.goto("/settings");
  await expect(page.getByTestId("api-version")).toHaveText(system.api_version);
});
