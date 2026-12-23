/**
 * Phase 2 gate: the whole demo path (docs/process/DEMO_RUNBOOK.md) from the keyboard, with a Studio
 * session in it. No mouse event and no focus set by the test: every control is reached with Tab,
 * the console's own keys, or the palette, as a presenter at a lectern would.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";

import { collectErrors, PINNED } from "./helpers.js";
import { studioEnabled } from "./studioApi.js";

const heading = (page: Page) => page.locator("main h1");
const press = async (page: Page, ...keys: string[]) => {
  for (const key of keys) await page.keyboard.press(key);
};

/** Tab, from where the reader is, until `target` has the focus. */
async function tabTo(page: Page, target: Locator, most = 150) {
  await expect(target).toBeVisible();
  for (let i = 0; i < most; i += 1) {
    if (await target.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error(`${target.toString()} is not reached within ${String(most)} Tabs`);
}

/** Past the bar and the navigation: the first stop of every page is the skip link. */
async function toContent(page: Page) {
  await tabTo(page, page.getByRole("link", { name: "Skip to content" }));
  await press(page, "Enter");
  await expect(page.locator("#main")).toBeFocused();
}

/** Choose `option` in a select that has the focus. */
async function choose(page: Page, option: string) {
  await press(page, "Enter");
  await expect(page.getByRole("option", { name: option })).toBeVisible();
  await page.keyboard.type(option);
  await press(page, "Enter");
}

test("the demo, from a recorded run to a live attack, without a mouse", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  const errors = collectErrors(page);
  await page.goto("/", { waitUntil: "networkidle" });

  // Pick the run.
  await press(page, "r");
  await page.keyboard.type("e2_detection backdoor 40 seed 0");
  await press(page, "Enter");
  await expect(page).toHaveURL(new RegExp(PINNED));

  // Overview: from the number of quarantined clients to the clients themselves.
  await toContent(page);
  await tabTo(page, page.getByRole("button", { name: /^Quarantined/ }));
  await press(page, "Enter");
  await expect(heading(page)).toHaveText("Clients");
  await expect(page).toHaveURL(/verdict=QUARANTINE/);

  // One client: why it was held back, and what the verdict rests on.
  const row = page.getByRole("grid", { name: "Clients" }).getByRole("row", { name: /client-04/ });
  await tabTo(page, row);
  await press(page, "Enter");
  const client = page.getByRole("dialog");
  await expect(client.getByRole("heading", { name: "client-04" })).toBeVisible();
  await expect(client).toContainText("unusually similar to its nearest peers");
  await press(page, "Escape");
  await expect(client).toBeHidden();

  // Spectral, with the simulator's labels beside the engine's verdicts.
  await press(page, "g", "s");
  await expect(heading(page)).toHaveText("Spectral");
  await toContent(page);
  const truth = page.getByRole("switch", { name: "Simulation ground truth" });
  await tabTo(page, truth);
  await press(page, "Space");
  await expect(truth).toBeChecked();

  // Studio: a ring joins a clean network while it runs.
  if (await studioEnabled(request)) {
    await press(page, "g", "t");
    await expect(heading(page)).toHaveText("Studio");
    await toContent(page);
    await tabTo(
      page,
      page.getByRole("button", { name: "Use preset Late-joining ring at round 4" }),
    );
    await press(page, "Enter");
    await expect(page).toHaveURL(/\/studio\/scenarios\/[0-9a-f]{16}/);
    await toContent(page);
    const settings = page.getByRole("form", { name: "Scenario settings" });
    const mode = settings.getByRole("combobox", { name: "Mode" });
    await tabTo(page, mode);
    await choose(page, "Fast preview (synthetic)");
    await expect(mode).toHaveText("Fast preview (synthetic)");
    const save = settings.getByRole("button", { name: "Save" });
    // Real training is the default; where the model cannot be trained, the preview already is.
    if (await save.isEnabled()) {
      await tabTo(page, save);
      await press(page, "Enter");
    }
    await expect(save).toBeDisabled();
    await tabTo(page, page.getByRole("button", { name: "Start session" }));
    await press(page, "Enter");
    await expect(page).toHaveURL(/\/studio\/sessions\/[0-9a-f]{16}/);

    await toContent(page);
    await tabTo(page, page.getByRole("button", { name: "Run to end" }));
    await press(page, "Enter");
    await expect(page.getByTestId("session-status")).toHaveText("Finished", { timeout: 90_000 });
    const quarantined = page.locator("li[data-group=QUARANTINE]");
    await expect(quarantined).toHaveCount(8);
    await tabTo(page, quarantined.first().getByRole("button"));
    await press(page, "Enter");
    await expect(page.getByTestId("node-detail")).toContainText("Quarantined");
    // Back to the round before the ring: nobody is held back.
    await press(page, "[", "[", "[");
    await expect(page).toHaveURL(/view=2/);
    await expect(quarantined).toHaveCount(0);
  }

  // The evidence: measured results, the record of one client, the policy, the chain.
  await press(page, "g", "b");
  await expect(heading(page)).toHaveText("Benchmarks");
  await press(page, "g", "a");
  await expect(heading(page)).toHaveText("Audit log");
  await press(page, "/");
  await page.keyboard.type("client-04");
  await press(page, "Enter");
  await expect(page).toHaveURL(/client_id=client-04/);
  for (const name of ["Policy", "Chain and ledger", "Overview"]) {
    await press(page, "Tab", "ControlOrMeta+k");
    await page.keyboard.type(`go to ${name}`);
    await press(page, "Enter");
    await expect(heading(page)).toHaveText(name);
  }
  expect(errors).toEqual([]);
});
