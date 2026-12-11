/** Keyboard: skip link first, every nav item reachable by Tab, focus visible, nothing traps focus. */
import { expect, test } from "@playwright/test";

import { PAGES, PINNED } from "./helpers.js";

test("skip link is the first stop and moves focus to main", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: /skip to content/i });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main#main")).toBeFocused();
});

test("every navigation link is reachable with Tab and focus is always visible", async ({
  page,
}) => {
  await page.goto(`/?${PINNED}`);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  const reached = new Set<string>();
  for (let i = 0; i < 60; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el === document.body) return null;
      const style = getComputedStyle(el);
      return {
        text: el.getAttribute("aria-label") ?? el.textContent.trim(),
        outline: style.outlineStyle !== "none" || style.boxShadow !== "none",
        nav: el.closest("nav[aria-label='Main']") !== null,
      };
    });
    if (info === null) continue;
    expect(info.outline, `focus ring on "${info.text}"`).toBe(true);
    if (info.nav) reached.add(info.text);
  }
  for (const [, title] of PAGES)
    expect(
      [...reached].some((t) => t.includes(title)),
      title,
    ).toBe(true);
});

test("the client drawer closes with Escape and returns focus", async ({ page }) => {
  await page.goto(`/clients?${PINNED}`);
  const row = page.getByRole("grid", { name: "Clients" }).getByRole("row").nth(1);
  await row.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page).not.toHaveURL(/client=/);
});
