/**
 * Studio acceptance (I-30, I-31), driven only through the UI against the real API and worker.
 *
 * - I-30: build a 20-node scenario with a 40% Sybil ring in under 60 s.
 * - I-31: in a 12-node network, an 8-node ring added at round 3 is quarantined, in under 2 min.
 * - I-32: one click opens a printable report of that session (every manifest hash in it), and an
 *   aggregator comparison started from the builder finishes with every arm on one roster and seed.
 *
 * Real LoRA training is the default mode (2026-12-17). I-31 and I-32 time the firewall and the
 * Studio controls, so they choose "Fast preview (synthetic)" explicitly: a real 12-node session on a
 * laptop CPU takes minutes per round. I-30 builds with the real default.
 *
 * Both skip, with the reason, when the API runs without DELORA_LAB_ENABLED=1 (the Studio is off).
 */
import { expect, test, type Page } from "@playwright/test";

import { API_URL, collectErrors, expectNoAxeViolations } from "./helpers.js";

async function studioEnabled(page: Page) {
  const res = await page.request.get(`${API_URL}/api/v1/studio/scenarios`);
  return res.status() !== 403;
}

/** A new, empty scenario from the Studio page; resolves on its builder. */
async function newScenario(page: Page) {
  await page.goto("/studio");
  await page.getByRole("button", { name: "New scenario" }).click();
  await expect(page).toHaveURL(/\/studio\/scenarios\/[0-9a-f]{16}/);
  await expect(page.getByRole("form", { name: "Scenario settings" })).toBeVisible();
}

/** Switch the open scenario to the synthetic fast preview (the default is real training). */
async function useFastPreview(page: Page) {
  const settings = page.getByRole("form", { name: "Scenario settings" });
  await expect(settings.getByRole("combobox", { name: "Mode" })).toHaveText(/Real/);
  await settings.getByRole("combobox", { name: "Mode" }).click();
  await page.getByRole("option", { name: "Fast preview (synthetic)" }).click();
  await expect(settings.getByRole("combobox", { name: "Mode" })).toHaveText(/Fast preview/);
}

async function addHonest(page: Page, count: number) {
  await page.getByRole("button", { name: "Add honest nodes" }).click();
  const dialog = page.getByRole("dialog", { name: "Add honest nodes" });
  await dialog.getByLabel("Nodes", { exact: true }).fill(String(count));
  await dialog.getByRole("button", { name: "Add nodes" }).click();
  await expect(dialog).toBeHidden();
}

async function addRing(page: Page, count: number) {
  await page.getByRole("button", { name: "Add Sybil ring" }).click();
  const dialog = page.getByRole("dialog", { name: "Add Sybil ring" });
  await dialog.getByLabel("Ring members", { exact: true }).fill(String(count));
  await dialog.getByRole("button", { name: "Add ring" }).click();
  await expect(dialog).toBeHidden();
}

test("I-30: a 20-node scenario with a 40% Sybil ring is built in under 60 s", async ({ page }) => {
  test.skip(!(await studioEnabled(page)), "the Studio is disabled (DELORA_LAB_ENABLED unset)");
  const errors = collectErrors(page);
  const started = Date.now();
  await newScenario(page);
  await addHonest(page, 12);
  await addRing(page, 8);
  await expect(page.getByTestId("n-nodes")).toHaveText("20");
  await expect(page.getByTestId("n-malicious")).toHaveText("8");
  const elapsed = Date.now() - started;
  test.info().annotations.push({ type: "build-ms", description: String(elapsed) });
  expect(elapsed).toBeLessThan(60_000);
  expect(errors).toEqual([]);
});

test("I-31: an 8-node ring added at round 3 of a 12-node network is quarantined in under 2 min", async ({
  page,
}) => {
  test.skip(!(await studioEnabled(page)), "the Studio is disabled (DELORA_LAB_ENABLED unset)");
  test.setTimeout(150_000);
  const errors = collectErrors(page);
  const started = Date.now();
  await newScenario(page);
  await useFastPreview(page);
  const settings = page.getByRole("form", { name: "Scenario settings" });
  await settings.getByLabel("Rounds").fill("6");
  await settings.getByRole("button", { name: "Save" }).click();
  await expect(settings.getByRole("button", { name: "Save" })).toBeDisabled();
  await addHonest(page, 12);
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page).toHaveURL(/\/studio\/sessions\/[0-9a-f]{16}/);

  const counter = page.getByTestId("round-counter");
  const status = page.getByTestId("session-status");
  for (let r = 1; r <= 3; r += 1) {
    await page.getByRole("button", { name: "Run round" }).click();
    await expect(counter).toHaveText(`Round ${String(r)} of 6`, { timeout: 30_000 });
    await expect(status).toHaveText("Paused", { timeout: 30_000 });
  }
  // Between rounds: the ring joins from the next round (round index 3).
  await addRing(page, 8);
  const ring = page.locator("li[data-node^='sybil-']");
  await expect(ring).toHaveCount(8);
  await page.getByRole("button", { name: "Run to end" }).click();
  await expect(status).toHaveText("Finished", { timeout: 90_000 });
  await expect(counter).toHaveText("Round 6 of 6");

  for (const tile of await ring.all())
    await expect(tile).toHaveAttribute("data-group", "QUARANTINE");
  const honest = page.locator("li[data-node^='node-']");
  await expect(honest).toHaveCount(12);
  for (const tile of await honest.all())
    await expect(tile).not.toHaveAttribute("data-group", "QUARANTINE");
  // The tiles say which role is the user's designation, not a finding.
  await expect(ring.first().getByRole("button")).toHaveAccessibleName(
    /designated role \(you assigned\)/i,
  );

  const elapsed = Date.now() - started;
  test.info().annotations.push({ type: "acceptance-ms", description: String(elapsed) });
  expect(elapsed).toBeLessThan(120_000);
  expect(errors).toEqual([]);

  // I-32 acceptance: one click produces the report.
  const [report] = await Promise.all([
    page.waitForEvent("popup"),
    page.getByRole("link", { name: "Report" }).click(),
  ]);
  await report.waitForLoadState();
  await expect(report.locator("h1")).toContainText("Studio session report");
  await expect(report.getByRole("note")).toContainText("Simulated");
  await expect(
    report.getByRole("heading", { name: "Manifest, result and policy hashes" }),
  ).toBeVisible();
  const hashes = await report.locator(".hash").allTextContents();
  expect(hashes.length).toBeGreaterThan(20 * 3);
  for (const h of hashes) expect(h).toMatch(/^[0-9a-f]{64}$/);
  expect(await report.locator("script").count()).toBe(0);
});

test("two windows on one scenario: a stale save is refused, and deleting asks first", async ({
  page,
}) => {
  test.skip(!(await studioEnabled(page)), "the Studio is off (DELORA_LAB_ENABLED=1 make api)");
  const form = (p: Page) => p.getByRole("form", { name: "Scenario settings" });
  const rename = async (p: Page, name: string) => {
    await form(p).getByLabel("Name").fill(name);
    await form(p).getByRole("button", { name: "Save" }).click();
  };
  await newScenario(page);
  const other = await page.context().newPage();
  await other.goto(page.url());
  await expect(form(other)).toBeVisible();

  await rename(page, "First window");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("First window");
  await rename(other, "Second window");
  const note = other.getByRole("alert");
  await expect(note).toContainText("Its name is “First window” now.");
  await expectNoAxeViolations(other);
  await note.getByRole("button", { name: "Save mine anyway" }).click();
  await expect(note).toHaveCount(0);
  await expect(other.getByRole("heading", { level: 1 })).toHaveText("Second window");

  await rename(page, "Third");
  await page.getByRole("alert").getByRole("button", { name: "Load the newest" }).click();
  await expect(form(page).getByLabel("Name")).toHaveValue("Second window");

  await page.getByRole("button", { name: "Delete", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Delete “Second window”?" });
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
  await expectNoAxeViolations(page);
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Delete", exact: true })).toBeFocused();
  await page.keyboard.press("Enter");
  await dialog.getByRole("button", { name: "Delete scenario" }).click();
  await expect(page).toHaveURL(/\/studio(\?|$)/);
  // Sessions of other people announce themselves too, so there can be more than one notice.
  await expect(page.getByTestId("toast").filter({ hasText: "Second window" })).toBeVisible();

  // The other window still shows it. What it says about a scenario that is gone:
  await rename(other, "Too late");
  await expect(other.getByRole("alert")).toContainText("no scenario");
});

test("I-32: a comparison runs every arm on one roster and seed, from the builder", async ({
  page,
}) => {
  test.skip(!(await studioEnabled(page)), "the Studio is disabled (DELORA_LAB_ENABLED unset)");
  test.setTimeout(150_000);
  const errors = collectErrors(page);
  await newScenario(page);
  await useFastPreview(page);
  await addHonest(page, 12);
  await addRing(page, 8);
  await page.getByRole("button", { name: "Compare aggregators" }).click();
  await expect(page).toHaveURL(/\/studio\/comparisons\/[0-9a-f]{16}/);
  await expect(page.getByTestId("comparison-status")).toHaveText("Finished", { timeout: 120_000 });
  await expect(page.getByTestId("identical")).toContainText("(checked)");
  await expect(page.getByText("Detection only", { exact: true })).toBeVisible();
  const rows = page.getByRole("grid", { name: "Comparison arms" }).getByRole("row");
  await expect(rows).toHaveCount(5); // header + 4 arms
  const fig = page.getByRole("figure", { name: "Malicious updates merged per round" });
  const tops = await fig
    .locator("svg")
    .evaluateAll((els) => els.map((e) => e.getAttribute("data-ymax")));
  expect(new Set(tops).size).toBe(1);
  expect(errors).toEqual([]);
});
