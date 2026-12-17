/** Every route (one theme): renders its heading from live API data, no console errors, no axe violations. */
import { expect, test } from "@playwright/test";

import { API_URL, collectErrors, expectNoAxeViolations, PAGES, PINNED } from "./helpers.js";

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

test("settings shows the live API version", async ({ page, request }) => {
  const system = (await (await request.get(`${API_URL}/api/v1/system`)).json()) as {
    api_version: string;
  };
  await page.goto("/settings");
  await expect(page.getByTestId("api-version")).toHaveText(system.api_version);
});
