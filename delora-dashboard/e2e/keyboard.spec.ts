/** Keyboard: skip link first, every nav item reachable by Tab, focus visible, nothing traps focus. */
import { expect, test, type Page } from "@playwright/test";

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
  await expect(row).toBeFocused();
});

/** How much of the focused control can be seen: 0 when something else lies over all of it. */
const focusSeen = (page: Page) =>
  page.evaluate(() => {
    const el = document.activeElement;
    if (el === null || el === document.body) return null;
    const box = el.getBoundingClientRect();
    const name = (el.getAttribute("aria-label") ?? el.textContent).trim().slice(0, 40);
    if (box.width === 0 || box.height === 0) return { name, seen: 1 };
    let seen = 0;
    for (let i = 1; i < 6; i++)
      for (let j = 1; j < 6; j++) {
        const x = box.left + (box.width * i) / 6;
        const y = box.top + (box.height * j) / 6;
        const top = document.elementFromPoint(x, y); // null outside the window
        if (top === null) continue;
        // In a drawing a transparent layer over the marks catches the pointer: it hides nothing.
        const sameDrawing = top.closest("svg") !== null && top.closest("svg") === el.closest("svg");
        if (el.contains(top) || top.contains(el) || sameDrawing) seen += 1;
      }
    return { name, seen };
  });

for (const width of [1440, 1024])
  for (const [path, title] of PAGES)
    test(`no focused control is hidden on ${title} at ${String(width)} px, forwards or backwards`, async ({
      page,
    }) => {
      test.setTimeout(60_000); // 240 questions to the browser
      await page.setViewportSize({ width, height: 800 });
      await page.goto(`${path}?${PINNED}`);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await page.waitForLoadState("networkidle");
      const hidden: string[] = [];
      let reached = 0;
      for (const key of ["Tab", "Shift+Tab"])
        for (let i = 0; i < 60; i++) {
          await page.keyboard.press(key);
          let focus = await focusSeen(page);
          if (focus?.seen === 0) {
            await page.waitForTimeout(250); // the tooltip of the control before is still closing
            focus = await focusSeen(page);
          }
          if (focus === null) break; // out of the page, into the browser's own controls
          reached += 1;
          if (focus.seen === 0) hidden.push(`${key}: ${focus.name}`);
        }
      expect(hidden).toEqual([]);
      expect(reached, "controls that got the focus").toBeGreaterThan(20);
    });

test("a notice does not lie over the control that has the focus", async ({ page }) => {
  await page.setViewportSize({ width: 600, height: 700 });
  await page.goto("/settings?view=design");
  const raise = page.getByRole("button", { name: "Toast", exact: true });
  await raise.focus();
  // The button stands where notices come up: at the right, near the lower edge of the window.
  await raise.evaluate((el) => {
    window.scrollBy(0, el.getBoundingClientRect().bottom - window.innerHeight + 24);
  });
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("toast")).toBeVisible();
  await expect.poll(async () => (await focusSeen(page))?.seen).toBe(25);
  // Another control of the same row, while the notice is still there
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("button", { name: "Drawer", exact: true })).toBeFocused();
  await expect.poll(async () => (await focusSeen(page))?.seen).toBe(25);
  await expect(page.getByTestId("toast")).toBeInViewport({ ratio: 1 });
});
