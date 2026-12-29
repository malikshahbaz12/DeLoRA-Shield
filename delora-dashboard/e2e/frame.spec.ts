/**
 * Phase 2: the frame around every page, in a real browser. It fits a window from 320 px, stands on
 * the page's own edges, hides nothing without a way to open it, finds any run from the keyboard,
 * and speaks of the run that the page shows.
 */
import { expect, test, type Page } from "@playwright/test";

import { collectErrors, expectNoAxeViolations, PAGES, PINNED } from "./helpers.js";
import { finishedSession, makeComparison, makeScenario, studioEnabled } from "./studioApi.js";

const heading = (page: Page) => page.locator("main h1");
const run = (page: Page) => page.getByRole("combobox", { name: "Experiment" });
const round = (page: Page) => page.getByRole("combobox", { name: "Round" });

/** What stands wider than the window: a reader would have to scroll sideways for it. */
const sticksOut = (page: Page) =>
  page.evaluate(() => {
    const over = (document.scrollingElement?.scrollWidth ?? 0) - window.innerWidth;
    return over > 0 ? `${String(over)} px wider than the window` : "fits";
  });

for (const width of [320, 640, 1024]) {
  test(`every page fits a window of ${String(width)} px`, async ({ page, request }) => {
    test.setTimeout(150_000);
    const urls = [
      ...PAGES.map(([path]) => `${path}?${PINNED}`),
      `/studio?${PINNED}&mode=quick`,
      `/admin/activity?${PINNED}`,
      `/admin/system?${PINNED}`,
      `/no-such-page?${PINNED}`,
    ];
    if (await studioEnabled(request)) {
      const scenario = await makeScenario(request, `Fits ${String(width)}`, 1);
      const session = await finishedSession(request, `Fits ${String(width)} too`, 1);
      urls.push(
        `/studio/scenarios/${scenario}`,
        `/studio/sessions/${session.id}`,
        `/studio/comparisons/${await makeComparison(request, scenario)}`,
      );
    }
    await page.setViewportSize({ width, height: 720 });
    const found: Record<string, string> = {};
    for (const url of urls) {
      await page.goto(url, { waitUntil: "networkidle" });
      await expect(heading(page)).toBeVisible();
      found[url] = await sticksOut(page);
    }
    expect(found).toEqual(Object.fromEntries(urls.map((u) => [u, "fits"])));
  });
}

/** The bar stands on the page's edges, its parts one after another. */
async function barIsInOrder(page: Page) {
  const box = async (l: ReturnType<Page["locator"]>) => {
    const b = await l.boundingBox();
    if (b === null) throw new Error("not on the page");
    return { left: b.x, right: b.x + b.width };
  };
  const title = await box(heading(page));
  const panel = await box(page.locator("main section").first());
  const control = await box(page.locator("[data-run-control]"));
  const account = await box(page.getByTestId("local-mode"));
  // The frame of the run control is 1 px outside its first part; a field ends 12 px after its text.
  expect(Math.abs(control.left - 1 - title.left)).toBeLessThanOrEqual(1);
  expect(Math.abs(account.right - 12 - panel.right)).toBeLessThanOrEqual(1);
  // Enough of the run's name to know it by, and the parts in a row one after another.
  expect(control.right - control.left).toBeGreaterThan(200);
  const parts = [
    control,
    await box(round(page)),
    await box(page.getByRole("button", { name: "Next round" })),
    await box(page.getByTestId("run-mode")),
    await box(page.getByRole("button", { name: "Status and environment" })),
    await box(page.getByRole("button", { name: "Pause live updates" })),
    account,
  ];
  parts.slice(1).forEach((p, i) => {
    expect(p.left, `part ${String(i + 1)}`).toBeGreaterThanOrEqual((parts[i]?.right ?? 0) - 1);
  });
}

for (const width of [1024, 1280, 1440, 1920]) {
  test(`the bar stands on the page's edges at ${String(width)} px, and nothing overlaps`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 720 });
    await page.goto(`/clients?${PINNED}`, { waitUntil: "networkidle" });
    await barIsInOrder(page);
  });

  test(`the bar has room for the name of another active policy at ${String(width)} px`, async ({
    page,
  }) => {
    await page.route("**/api/v1/system", async (route) => {
      const response = await route.fetch();
      const system = (await response.json()) as { active_policy: object };
      await route.fulfill({
        response,
        json: { ...system, active_policy: { ...system.active_policy, version: "0.10.0" } },
      });
    });
    await page.setViewportSize({ width, height: 720 });
    await page.goto(`/clients?${PINNED}`, { waitUntil: "networkidle" });
    const link = page.getByRole("banner").getByRole("link", { name: "Active policy 0.10.0" });
    if (width >= 1440) await expect(link).toBeVisible();
    await barIsInOrder(page);
  });
}

test("the status panel lists what the bar has no room for", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  const button = page.getByRole("button", { name: "Status and environment" });
  await button.focus();
  await page.keyboard.press("Enter");
  const panel = page.getByRole("dialog", { name: "Status and environment" });
  await expect(panel).toContainText("SINGLE_HOST_SEQUENTIAL_SIMULATION");
  for (const name of [
    "Updates",
    "Scored with",
    "Database",
    "Worker",
    "Runs folder",
    "Live updates",
  ])
    await expect(panel.getByText(name, { exact: true })).toBeVisible();
  await expect(panel.getByRole("link")).toHaveCount(2); // the active policy and the chain
  await expectNoAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(button).toBeFocused();
});

test("below 1024 px the navigation opens as a drawer, from the keyboard too", async ({ page }) => {
  await page.setViewportSize({ width: 800, height: 720 });
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();
  await page.getByRole("button", { name: "Open navigation" }).focus();
  await page.keyboard.press("Enter");
  const drawer = page.getByRole("dialog", { name: "Navigation" });
  await expect(drawer).toBeVisible();
  await expectNoAxeViolations(page);
  await drawer.getByRole("link", { name: "Audit log" }).focus();
  await page.keyboard.press("Enter");
  await expect(heading(page)).toHaveText("Audit log");
  await expect(drawer).toBeHidden();
});

test("any run is found and opened from the keyboard in under five seconds", async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  const started = Date.now();
  await page.keyboard.press("r");
  const search = page.getByRole("combobox", { name: "Search runs" });
  await expect(search).toBeFocused();
  await page.keyboard.type("e2_detection backdoor 60 seed 2");
  await expect(page.getByRole("status", { name: "Matches" })).toContainText(/^1 of \d+ runs$/);
  await page.keyboard.press("Enter");
  await expect(run(page)).toContainText("Backdoor 60%, α 0.5, seed 2");
  await expect(page).toHaveURL(/exp=e2_detection--backdoor-r0_6-a0_5-s2&round=round-000/);
  expect(Date.now() - started).toBeLessThan(5_000);
  expect(errors).toEqual([]);
});

test("the run picker shows a trace of the run, and passes axe", async ({ page }) => {
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  await run(page).click();
  await expect(page.getByRole("dialog", { name: "Choose a run" })).toBeVisible();
  await expect(page.getByTestId("trace-thumb")).toHaveAccessibleName(
    /7 of 20 scored clients are above the threshold/,
  );
  await expectNoAxeViolations(page);
  await page.getByRole("combobox", { name: "Search runs" }).press("ArrowLeft");
  await expectNoAxeViolations(page);
});

test("a Studio session names its own run, and its rounds are stepped with [ and ]", async ({
  page,
  request,
}) => {
  test.skip(!(await studioEnabled(request)), "the Studio is disabled (DELORA_LAB_ENABLED unset)");
  test.setTimeout(150_000);
  const errors = collectErrors(page);
  const session = await finishedSession(request, "Own run", 3);
  // Another run was on screen before: the frame must not go on speaking of it.
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  await page.goto(`/studio/sessions/${session.id}`, { waitUntil: "networkidle" });
  await expect(run(page)).toContainText("Own run");
  await expect(round(page)).toHaveText("round-002");
  await page.keyboard.press("[");
  await expect(round(page)).toHaveText("round-001");
  await expect(page).toHaveURL(/view=1$/);
  await expect(page.getByText(/^round-001, left of the wall/)).toBeVisible();
  // To another page and back: the same run, the same round.
  await page.keyboard.press("g");
  await page.keyboard.press("c");
  await expect(heading(page)).toHaveText("Clients");
  await expect(page).toHaveURL(new RegExp(`exp=${session.exp}&round=round-001`));
  await expect(run(page)).toContainText("Own run");
  await expect(page.getByRole("grid", { name: "Clients" }).getByRole("row")).toHaveCount(21);
  expect(errors).toEqual([]);
});

const scrolled = (page: Page) => page.evaluate(() => Math.round(window.scrollY));

test("a link opens a page at its top, and Back returns to the place", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto(`/policy?${PINNED}`, { waitUntil: "networkidle" });
  await expect(page).toHaveTitle("Policy | DeLoRA-Shield");
  await page.mouse.move(700, 300);
  await page.mouse.wheel(0, 700);
  await expect.poll(() => scrolled(page)).toBeGreaterThan(500);
  await page.waitForTimeout(300); // the wheel moves smoothly
  const place = await scrolled(page);
  const open = page.getByRole("navigation", { name: "Main" }).getByRole("link", {
    name: "Settings",
  });
  await open.click();
  await expect(page).toHaveTitle("Settings | DeLoRA-Shield");
  expect(await scrolled(page)).toBe(0);
  await expect(open).toBeFocused();
  await expect(page.getByTestId("page-announcer")).toHaveText("Settings");
  const near = async () => Math.abs((await scrolled(page)) - place);
  await page.goBack();
  await expect(page).toHaveTitle("Policy | DeLoRA-Shield");
  await expect.poll(near).toBeLessThanOrEqual(40);
  // and forward again, and back when the whole console had to load once more
  await page.goForward();
  await expect(page).toHaveTitle("Settings | DeLoRA-Shield");
  await expect.poll(() => scrolled(page)).toBe(0);
  await page.reload({ waitUntil: "networkidle" });
  await page.goBack();
  await expect(page).toHaveTitle("Policy | DeLoRA-Shield");
  await expect.poll(near).toBeLessThanOrEqual(40);
  // a reload keeps the place too
  await page.reload();
  await expect.poll(near).toBeLessThanOrEqual(40);
});

test("a reader who scrolls is not pulled back", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto(`/policy?${PINNED}`, { waitUntil: "networkidle" });
  await page.evaluate(() => {
    window.scrollTo(0, 700);
  });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Model" }).click();
  await expect(page).toHaveTitle("Model | DeLoRA-Shield");
  await page.reload({ waitUntil: "networkidle" });
  // the policy comes late: by then the reader has gone back to the top
  let answer: () => void = () => undefined;
  const late = new Promise<void>((done) => {
    answer = done;
  });
  await page.route("**/api/v1/policies**", async (route) => {
    await late;
    await route.continue();
  });
  await page.goBack();
  await expect(page).toHaveTitle("Policy | DeLoRA-Shield");
  await page.mouse.move(700, 300);
  await page.mouse.wheel(0, -2000);
  await expect.poll(() => scrolled(page)).toBe(0);
  answer();
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(300);
  expect(await scrolled(page)).toBe(0);
});

test("another round or an open client leaves the page where it is", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto(`/clients?${PINNED}`, { waitUntil: "networkidle" });
  await page.evaluate(() => {
    window.scrollTo(0, 260);
  });
  const place = await scrolled(page);
  expect(place).toBeGreaterThan(100);
  await page.getByRole("grid", { name: "Clients" }).getByRole("row").nth(5).click();
  await expect(page).toHaveURL(/client=/);
  expect(await scrolled(page)).toBe(place);
  await page.goBack();
  await expect(page).not.toHaveURL(/client=/);
  expect(await scrolled(page)).toBe(place);
});

/** The design reference has a button that raises a notice. */
const NOTICE = { name: "Toast", exact: true };

test("a notice that comes up under a resting pointer goes away by itself", async ({ page }) => {
  await page.goto("/settings?view=design");
  const raise = page.getByRole("button", NOTICE);
  await raise.focus();
  const { width, height } = page.viewportSize() ?? { width: 1280, height: 720 };
  await page.mouse.move(width - 120, height - 40);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("toast")).toBeVisible();
  await expect(page.getByTestId("toast")).toHaveCount(0, { timeout: 7_000 });
});

test("a dismissed notice does not make the next one stay", async ({ page }) => {
  await page.goto("/settings?view=design");
  const raise = page.getByRole("button", NOTICE);
  await raise.click();
  await page.getByRole("button", { name: "Dismiss notification" }).click();
  await expect(page.getByTestId("toast")).toHaveCount(0);
  await raise.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("toast")).toBeVisible();
  await expect(page.getByTestId("toast")).toHaveCount(0, { timeout: 7_000 });
});
