/** Every route, both themes: renders its heading from live API data, no console errors, no axe violations. */
import { expect, test } from "@playwright/test";

import { collectErrors, expectNoAxeViolations, PAGES, PINNED, setTheme } from "./helpers.js";

for (const theme of ["light", "dark"] as const) {
  for (const [path, title] of PAGES) {
    test(`${path} (${theme}) renders and passes axe`, async ({ page }) => {
      await setTheme(page, theme);
      const errors = collectErrors(page);
      await page.goto(`${path}?${PINNED}`);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expectNoAxeViolations(page);
      expect(errors).toEqual([]);
    });
  }
}

test("settings shows the live API version", async ({ page, request }) => {
  const { API_URL } = await import("./helpers.js");
  const system = (await (await request.get(`${API_URL}/api/v1/system`)).json()) as {
    api_version: string;
  };
  await page.goto("/settings");
  await expect(page.getByTestId("api-version")).toHaveText(system.api_version);
});
