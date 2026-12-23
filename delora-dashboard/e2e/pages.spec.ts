/**
 * Phase 3: what each page promises about its layout, in a real browser at the size the console is
 * designed for (1440 x 900), on the recorded run.
 */
import { expect, test, type Page } from "@playwright/test";

import { PINNED } from "./helpers.js";

test.use({ viewport: { width: 1440, height: 900 } });

/** Everything on the page that a reader would have to scroll sideways, by its name. */
const cutOff = (page: Page) =>
  page.evaluate(() =>
    Array.from(document.querySelectorAll<HTMLElement>("main *"))
      .filter(
        (el) =>
          el.scrollWidth > el.clientWidth + 1 &&
          ["auto", "scroll"].includes(getComputedStyle(el).overflowX),
      )
      .map((el) => {
        const name = el.querySelector("[aria-label]")?.getAttribute("aria-label") ?? el.tagName;
        return `${name}: ${String(el.scrollWidth - el.clientWidth)} px`;
      }),
  );

test("Overview shows the first of the highest-risk clients without scrolling", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  const first = page.getByRole("grid", { name: "Highest-risk clients" }).getByRole("row").nth(1);
  await expect(first).toContainText("client-");
  const box = await first.boundingBox();
  expect((box?.y ?? Infinity) + (box?.height ?? 0)).toBeLessThanOrEqual(900);
});

for (const [path, grid] of [
  ["/clients", "Clients"],
  ["/audit", "Audit records"],
] as const) {
  test(`every column of the table on ${path} is on screen`, async ({ page }) => {
    await page.goto(`${path}?${PINNED}`);
    await expect(page.getByRole("grid", { name: grid }).getByRole("row").nth(1)).toBeVisible();
    expect(await cutOff(page)).toEqual([]);
  });
}
