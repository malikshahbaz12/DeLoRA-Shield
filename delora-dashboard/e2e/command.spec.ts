/**
 * I-26 against the real API and the production build: axe with the command palette open, and
 * the demo path (docs/process/DEMO_RUNBOOK.md) driven from the keyboard alone: no mouse events
 * after the first page load.
 */
import { expect, test, type Page } from "@playwright/test";

import { API_URL, collectErrors, expectNoAxeViolations, PINNED } from "./helpers.js";

/** Run a palette command; `option` waits for a result that loads with the palette (clients). */
async function palette(page: Page, query: string, option?: string) {
  await page.keyboard.press("ControlOrMeta+k");
  const box = page.getByRole("combobox", { name: "Search commands" });
  await expect(box).toBeFocused();
  await page.keyboard.type(query);
  // the clients request parses the run's audit log; under a parallel suite it can take seconds
  if (option !== undefined)
    await expect(page.getByRole("option", { name: option })).toBeVisible({ timeout: 15_000 });
  await page.keyboard.press("Enter");
  await expect(box).toBeHidden();
}

async function heading(page: Page, name: string) {
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

test("axe passes with the command palette and the shortcuts help open", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  await heading(page, "Overview");
  await page.keyboard.press("ControlOrMeta+k");
  const box = page.getByRole("combobox", { name: "Search commands" });
  await expect(box).toBeFocused();
  await expect(page.getByRole("listbox", { name: "Commands" })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.keyboard.type("client");
  await page.keyboard.press("ArrowDown");
  await expectNoAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(box).toBeHidden();
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeVisible();
  await expectNoAxeViolations(page);
});

/** The text the browser marks as matching the query. */
const marked = (page: Page) =>
  page.evaluate(() => {
    const words: string[] = [];
    CSS.highlights.forEach((highlight, name) => {
      if (name !== "match") return;
      highlight.forEach((range) => {
        const text = range.startContainer.textContent ?? "";
        words.push(text.slice(range.startOffset, range.endOffset));
      });
    });
    return words;
  });

test("the letters that match are marked while you type, and nothing stays marked", async ({
  page,
}) => {
  await page.goto(`/?${PINNED}`);
  await heading(page, "Overview");
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("combobox", { name: "Search commands" })).toBeFocused();
  expect(await marked(page)).toEqual([]);
  await page.keyboard.type("go benchm");
  await expect.poll(async () => (await marked(page)).slice(0, 2)).toEqual(["Go", "Benchm"]);
  await expectNoAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect.poll(() => marked(page)).toEqual([]);
});

test("runs can be told apart in the palette on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 760 });
  await page.goto(`/?${PINNED}`);
  await heading(page, "Overview");
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("combobox", { name: "Search commands" })).toBeFocused();
  await page.keyboard.type("e2_detection backdoor 40");
  const words = page.getByText("Backdoor 40%, α 0.5, seed 1", { exact: true });
  await expect(words).toBeVisible();
  // Not only there: all of it can be read.
  expect(await words.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  expect(
    await page
      .getByRole("option")
      .first()
      .evaluate((el) => el.scrollWidth),
  ).toBeLessThan(360);
});

test("the demo path can be driven from the keyboard alone", async ({ page, request }) => {
  test.setTimeout(120_000);
  const errors = collectErrors(page);
  await page.goto(`/?${PINNED}`);
  await heading(page, "Overview");
  await expect(page.getByRole("button", { name: /^Quarantined/ })).toBeVisible();

  // Spectral: g s keeps the selected run.
  await page.keyboard.press("g");
  await page.keyboard.press("s");
  await heading(page, "Spectral");
  await expect(page).toHaveURL(/exp=e2_detection/);

  // Open a client by id from the palette; Esc closes its drawer.
  await palette(page, "open client client-03", "Open client client-03");
  await expect(page).toHaveURL(/\/clients\?.*client=client-03/);
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText("Why")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(page).not.toHaveURL(/client=/);

  // "/" focuses the table search; typing there fires no shortcut.
  await page.keyboard.press("/");
  const search = page.getByPlaceholder("client-07");
  await expect(search).toBeFocused();
  await page.keyboard.type("client-0");
  await expect(page).toHaveURL(/\/clients\?.*q=client-0/);
  await page.keyboard.press("Tab");
  await expect(search).not.toBeFocused();

  // Studio Quick run from the palette, when the lab is enabled.
  const jobs = await request.get(`${API_URL}/api/v1/lab/jobs`);
  if (jobs.status() !== 403) {
    const idle = async () =>
      (
        (await (await request.get(`${API_URL}/api/v1/lab/jobs`)).json()) as {
          running: string | null;
        }
      ).running === null;
    // A parallel test may start a lab run first (the API allows one at a time, 409 otherwise):
    // wait for the lab to be idle and try again, at most three times.
    for (let attempt = 0; attempt < 3 && !page.url().includes("job="); attempt += 1) {
      await expect.poll(idle, { timeout: 60_000 }).toBe(true);
      await palette(page, "start a quick run");
      await page.waitForURL(/\/studio\?.*job=/, { timeout: 5_000 }).catch(() => undefined);
    }
    await expect(page).toHaveURL(/\/studio\?.*job=/);
    const job = new URL(page.url()).searchParams.get("job") ?? "";
    // Real LoRA training is the default (2026-12-17): the palette started a real run, which takes
    // minutes on a laptop CPU. Check it is real and running, then cancel it to free the lab slot.
    const started = (await (await request.get(`${API_URL}/api/v1/lab/jobs/${job}`)).json()) as {
      request: { mode: string };
    };
    expect(started.request.mode).toBe("real");
    await expect(page.getByTestId("job-status")).toHaveText(/Queued|Running/);
    expect((await request.delete(`${API_URL}/api/v1/lab/jobs/${job}`)).ok()).toBe(true);
    await expect(page.getByTestId("job-status")).toHaveText("Cancelled", { timeout: 30_000 });
  }

  // Benchmarks, Audit log (filter by the client search), Policy and Chain.
  await palette(page, "experiment e2_detection--backdoor-r0_4-a0_5-s0");
  await page.keyboard.press("g");
  await page.keyboard.press("b");
  await heading(page, "Benchmarks");
  await page.keyboard.press("g");
  await page.keyboard.press("a");
  await heading(page, "Audit log");
  await page.keyboard.press("/");
  await expect(page.getByPlaceholder("client-07")).toBeFocused();
  await page.keyboard.type("client-03");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/client_id=client-03/);
  await page.keyboard.press("Tab");
  await palette(page, "go to policy");
  await heading(page, "Policy");
  await palette(page, "go to chain");
  await heading(page, "Chain and ledger");

  // Back to Overview; the help lists the shortcuts.
  await page.keyboard.press("g");
  await page.keyboard.press("o");
  await heading(page, "Overview");
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeVisible();
  await page.keyboard.press("Escape");
  expect(errors).toEqual([]);
});
