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

test.describe("Spectral", () => {
  const plot = (page: Page) => page.getByTestId("cluster-3d");
  const inside = async (page: Page, text: string | RegExp) => {
    const label = plot(page).getByText(text);
    await expect(label).toBeVisible();
    const [a, b] = [await label.boundingBox(), await plot(page).boundingBox()];
    if (a === null || b === null) throw new Error("not on screen");
    expect(a.x).toBeGreaterThanOrEqual(b.x);
    expect(a.y).toBeGreaterThanOrEqual(b.y);
    expect(a.x + a.width).toBeLessThanOrEqual(b.x + b.width);
    expect(a.y + a.height).toBeLessThanOrEqual(b.y + b.height);
  };

  test("the 3D plot names its axes inside its frame, in every view", async ({ page }) => {
    await page.goto(`/spectral?${PINNED}`);
    await expect(plot(page).locator("canvas")).toBeVisible();
    for (const name of [/^PC1 \(/, /^PC2 \(/, /^PC3 \(/]) await inside(page, name);
    const camera = page.getByRole("group", { name: "Camera" });
    await camera.getByRole("button", { name: "Top" }).click();
    for (const name of [/^PC1 \(/, /^PC2 \(/]) await inside(page, name);
    // the axis that points at the reader has no name: its ticks would stand on one spot
    await expect(plot(page).getByText(/^PC3 \(/)).toHaveCount(0);
    await camera.getByRole("button", { name: "Side" }).click();
    for (const name of [/^PC2 \(/, /^PC3 \(/]) await inside(page, name);
    await camera.getByRole("button", { name: "Reset" }).click();
    await inside(page, /^PC1 \(/);
  });

  test("the 3D plot names the selected client, in sight beside the open drawer", async ({
    page,
  }) => {
    await page.goto(`/spectral?${PINNED}&client=client-04`);
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible();
    await expect(plot(page).getByTestId("client-name")).toHaveText("client-04");
    const [a, b] = [await plot(page).boundingBox(), await drawer.boundingBox()];
    expect((a?.x ?? Infinity) + (a?.width ?? 0)).toBeLessThanOrEqual(b?.x ?? 0);
  });

  test("pointing at a score names its client in the 3D plot", async ({ page }) => {
    await page.goto(`/spectral?${PINNED}`);
    await expect(plot(page).locator("canvas")).toBeVisible();
    await page.getByRole("button", { name: / of client-15: / }).hover();
    await expect(plot(page).getByTestId("client-name")).toHaveText("client-15");
  });

  test("nothing of the plot shows over the top bar when the page scrolls under it", async ({
    page,
  }) => {
    await page.goto(`/spectral?${PINNED}`);
    await expect(plot(page).getByText(/^PC2 \(/)).toBeVisible();
    const bar = page.getByRole("banner").first();
    const before = await bar.screenshot({ animations: "disabled" });
    const top = (await plot(page).boundingBox())?.y ?? 0;
    // the names of the axes pass behind the bar one after the other
    for (const dy of [0, 40, 120, 200, 280, 360]) {
      await page.evaluate((y) => {
        window.scrollTo(0, y);
      }, top + dy);
      await page.waitForTimeout(100);
      expect(Buffer.compare(before, await bar.screenshot({ animations: "disabled" }))).toBe(0);
    }
  });
});
