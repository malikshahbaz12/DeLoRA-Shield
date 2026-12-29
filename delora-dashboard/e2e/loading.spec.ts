/**
 * While a page loads: something is drawn before the console's code has arrived, and what arrives
 * later does not push away what is already there (Q-13). Every answer of the API comes 0.6 s late.
 * Google calls a layout shift of up to 0.1 good (web.dev/articles/cls); here it is half of that.
 */
import { expect, test, type Page } from "@playwright/test";

import { PAGES, PINNED } from "./helpers.js";

const LATE_MS = 600;
const MOST = 0.05;

declare global {
  interface Window {
    seen: { shifts: { value: number; what: string[] }[]; tooWide: number };
  }
}

/** Notes every layout shift, and by how much the page was ever wider than its window. */
async function watch(page: Page) {
  await page.addInitScript(() => {
    window.seen = { shifts: [], tooWide: 0 };
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const e = entry as unknown as {
          value: number;
          hadRecentInput: boolean;
          startTime: number;
          sources: { node: Node | null; previousRect: DOMRect; currentRect: DOMRect }[];
        };
        if (e.hadRecentInput) continue;
        window.seen.shifts.push({
          value: e.value,
          what: e.sources.map(({ node, previousRect: a, currentRect: b }) => {
            const el = node instanceof Element ? node : node?.parentElement;
            const name = `${el?.tagName.toLowerCase() ?? "?"} "${(el?.textContent ?? "").trim().slice(0, 40)}"`;
            const side = (r: DOMRect) => [r.x, r.y, r.width, r.height].map(Math.round).join(",");
            return `${String(Math.round(e.startTime))} ms: ${name} ${side(a)} -> ${side(b)}`;
          }),
        });
      }
    }).observe({ type: "layout-shift", buffered: true });
    const look = () => {
      const { scrollWidth, clientWidth } = document.documentElement;
      window.seen.tooWide = Math.max(window.seen.tooWide, scrollWidth - clientWidth);
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
}

async function answerLate(page: Page) {
  await page.route("**/api/v1/**", async (route) => {
    await new Promise((later) => setTimeout(later, LATE_MS));
    await route.continue().catch(() => undefined); // the page may be closed by then
  });
}

/** Something that waits until the test lets it go on. */
function gate() {
  let open = () => {
    /* replaced below */
  };
  const opened = new Promise<void>((go) => {
    open = go;
  });
  return {
    open: () => {
      open();
    },
    opened,
  };
}

/** The page has all its answers, also to the questions that follow from the first ones. */
async function settled(page: Page) {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("status", { name: "Loading" })).toHaveCount(0);
  await page.waitForTimeout(300);
}

const ALL: readonly string[] = [
  ...PAGES.map(([path]) => `${path}?${PINNED}`),
  "/studio?mode=comparisons",
  "/studio?mode=quick",
  "/admin/activity",
  "/admin/system",
];

for (const motion of ["no-preference", "reduce"] as const) {
  test.describe(`motion: ${motion}`, () => {
    test.use({ viewport: { width: 1440, height: 900 }, contextOptions: { reducedMotion: motion } });
    for (const address of ALL) {
      test(`nothing jumps while ${address.replace(PINNED, "run")} loads`, async ({ page }) => {
        await watch(page);
        await answerLate(page);
        await page.goto(address);
        await settled(page);
        const { shifts, tooWide } = await page.evaluate(() => window.seen);
        const sum = shifts.reduce((a, s) => a + s.value, 0);
        const report = shifts.map((s) => `${s.value.toFixed(3)}\n    ${s.what.join("\n    ")}`);
        expect(sum, report.join("\n")).toBeLessThanOrEqual(MOST);
        expect(tooWide, "wider than the window").toBe(0);
      });
    }
  });
}

test("the mark is drawn before the console's code has arrived, and stays until it knows who reads", async ({
  page,
}) => {
  const code = gate();
  const account = gate();
  await page.route(/\/assets\/.*\.js$/, async (route) => {
    await code.opened;
    await route.continue();
  });
  await page.route("**/api/v1/auth/me", async (route) => {
    await account.opened;
    await route.continue();
  });
  await page.goto("/", { waitUntil: "commit" });
  const mark = page.getByTestId("start");
  await expect(mark).toBeVisible();
  const place = await mark.locator("svg").boundingBox();
  code.open();
  await page.waitForRequest("**/api/v1/auth/me");
  await page.waitForTimeout(300);
  await expect(mark).toBeVisible();
  expect(await mark.locator("svg").boundingBox()).toEqual(place);
  await expect(page.getByRole("navigation")).toHaveCount(0);
  account.open();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(mark).toHaveCount(0);
});
