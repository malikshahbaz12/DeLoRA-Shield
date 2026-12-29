/**
 * The page Live nodes with runs in it (ADR-023). The recorded answers are served in place of the
 * API's, because a real round needs a worker, the model and four computers: one run has its first
 * round open, the other is over.
 */
import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./helpers.js";

interface Recorded {
  request: { method: string; path: string };
  status: number;
  body: { id?: string; name?: string };
}
const read = (name: string) =>
  JSON.parse(
    readFileSync(new URL(`../src/test/fixtures/${name}.json`, import.meta.url), "utf8"),
  ) as Recorded;

const open = read("live-run-open");
const over = read("live-run-finished");
const ANSWERS = [read("live-runs-two"), open, over, read("live-run-finished-clients")];

async function withRuns(page: Page) {
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const adding = request.method() === "POST" && path === `${open.request.path}/nodes`;
    const found = adding
      ? { status: 201, body: { id: "gul", key: "EXAMPLE", run_id: open.body.id } }
      : ANSWERS.find((r) => r.request.method === request.method() && r.request.path === path);
    if (found === undefined) {
      await route.fallback();
      return;
    }
    await route.fulfill({
      status: found.status,
      headers: {
        "access-control-allow-origin": request.headers().origin ?? "*",
        "access-control-allow-credentials": "true",
      },
      json: found.body,
    });
  });
}

const tooWide = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

for (const width of [1440, 1280, 390]) {
  test.describe(`${String(width)} px`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("an open round fits the page and has no accessibility fault", async ({ page }) => {
      await withRuns(page);
      await page.goto("/live");
      await expect(
        page.getByRole("heading", { name: "2 of 5 nodes have sent their update" }),
      ).toBeVisible();
      await expect(page.getByRole("grid", { name: "Nodes of Campus laptops" })).toBeVisible();
      expect(await tooWide(page)).toBeLessThanOrEqual(0);
      await expectNoAxeViolations(page);
    });

    test("a finished run fits the page and has no accessibility fault", async ({ page }) => {
      await withRuns(page);
      await page.goto(`/live?live=${over.body.id ?? ""}`);
      await expect(
        page.getByRole("heading", { name: "4 of 5 updates were merged in the last round" }),
      ).toBeVisible();
      expect(await tooWide(page)).toBeLessThanOrEqual(0);
      await expectNoAxeViolations(page);
    });

    test("the key of a new node fits its window", async ({ page }) => {
      await withRuns(page);
      await page.goto("/live");
      await page.getByRole("button", { name: "Add node" }).click();
      const form = page.getByRole("form", { name: "Add a node" });
      await form.getByLabel("Name").fill("gul");
      await expectNoAxeViolations(page);
      await form.getByRole("button", { name: "Add node" }).click();
      const dialog = page.getByRole("dialog", { name: "Node gul was added" });
      await expect(dialog.getByText("export DELORA_NODE_KEY=EXAMPLE")).toBeVisible();
      const wide = await dialog.evaluate((el) => el.scrollWidth - el.clientWidth);
      expect(wide).toBeLessThanOrEqual(0);
      await expectNoAxeViolations(page);
    });
  });
}

test("the key can be copied where the browser has no clipboard", async ({ page }) => {
  // On http in a local network, where the nodes of a round are, navigator.clipboard is missing.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", { value: undefined });
  });
  await withRuns(page);
  await page.goto("/live");
  await page.getByRole("button", { name: "Add node" }).click();
  const form = page.getByRole("form", { name: "Add a node" });
  await form.getByLabel("Name").fill("gul");
  await form.getByRole("button", { name: "Add node" }).click();
  const dialog = page.getByRole("dialog", { name: "Node gul was added" });
  await dialog.getByRole("button", { name: /^Copy command export DELORA_NODE_KEY/ }).click();
  await expect(page.getByText("Command copied.")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Command copied" })).toBeFocused();
  await page.goto("/clients");
  const field = page
    .getByRole("searchbox")
    .or(page.getByLabel(/client id/i))
    .first();
  await field.focus();
  await page.keyboard.press("ControlOrMeta+V");
  await expect(field).toHaveValue("export DELORA_NODE_KEY=EXAMPLE");
});
