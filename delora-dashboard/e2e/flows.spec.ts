/** User flows against the real API and the production build. Numbers are compared with the API. */
import { expect, type Page, test } from "@playwright/test";

import { API_URL, collectErrors, PINNED } from "./helpers.js";

const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";

test("Overview tiles match the API and open the filtered client list", async ({
  page,
  request,
}) => {
  const round = (await (
    await request.get(`${API_URL}/api/v1/experiments/${EXP}/rounds/round-000`)
  ).json()) as {
    result: { n_clients: number; verdict_counts: Record<string, number> };
  };
  await page.goto(`/?${PINNED}`);
  const quarantined = page.getByRole("button", { name: /^Quarantined/ });
  await expect(quarantined).toContainText(String(round.result.verdict_counts.QUARANTINE));
  await expect(page.getByRole("button", { name: /^Clients/ })).toContainText(
    String(round.result.n_clients),
  );
  await quarantined.click();
  await expect(page).toHaveURL(/\/clients\?.*verdict=QUARANTINE/);
  const rows = page.getByRole("grid", { name: "Clients" }).getByRole("row");
  await expect(rows).toHaveCount((round.result.verdict_counts.QUARANTINE ?? 0) + 1);
});

test("Spectral renders the 3D view with WebGL and selecting a client opens the drawer", async ({
  page,
}) => {
  const errors = collectErrors(page);
  await page.goto(`/spectral?${PINNED}`);
  const canvas = page.getByTestId("cluster-3d");
  // the projection may be computed now, beside the other tests' sessions (perf.spec.ts times it)
  await expect(canvas.locator("canvas")).toBeVisible({ timeout: 15_000 });
  await canvas.focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("+");
  await page.getByRole("button", { name: "2D" }).click();
  await expect(page).toHaveURL(/view=2d/);
  const point = page.getByTestId("scatter-2d").locator("[data-verdict]").first();
  await point.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page).toHaveURL(/client=client-/);
  expect(errors).toEqual([]);
});

/** What a driver reset or a laptop that wakes up does to a 3D drawing. */
const takeGraphicsAway = (page: Page) =>
  page
    .getByTestId("cluster-3d")
    .locator("canvas")
    .evaluate((el) => {
      const gl = (el as HTMLCanvasElement).getContext("webgl2");
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
    });

test("when the browser takes the graphics memory away, the clients stay on the page", async ({
  page,
}) => {
  const errors = collectErrors(page);
  await page.goto(`/spectral?${PINNED}`);
  const canvas = page.getByTestId("cluster-3d").locator("canvas");
  await expect(canvas).toBeVisible({ timeout: 15_000 });
  await takeGraphicsAway(page);

  await expect(page.getByTestId("scatter-2d")).toBeVisible();
  const note = page.getByText("The browser stopped the 3D view.");
  await expect(note).toBeVisible();
  await expect(page.getByRole("button", { name: "2D", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  // The choice of the reader is still 3D: a link to this page does not turn into the 2D view.
  await expect(page).not.toHaveURL(/view=2d/);

  await page.getByRole("button", { name: "3D", exact: true }).click();
  await expect(canvas).toBeVisible();
  await expect(note).toHaveCount(0);

  // And when the graphics do not come back, the button says so and the page goes on.
  await takeGraphicsAway(page);
  await expect(note).toBeVisible();
  // The library wants to give back what the browser has taken already, and says that it cannot.
  const closing = "warning: THREE.WebGLRenderer: WEBGL_lose_context extension not supported.";
  expect(errors.filter((e) => e !== closing)).toEqual([]);
  await page.evaluate(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await page.getByRole("button", { name: "3D", exact: true }).click();
  await expect(page.getByText("3D view unavailable on this device")).toBeVisible();
  await expect(page.getByTestId("scatter-2d")).toBeVisible();
});

test("Studio Quick run runs a fast-preview job end to end, or explains how to enable it", async ({
  page,
  request,
}) => {
  const jobs = await request.get(`${API_URL}/api/v1/lab/jobs`);
  await page.goto("/studio?mode=quick");
  if (jobs.status() === 403) {
    await expect(page.getByText("The Detection Lab is disabled")).toBeVisible();
    await expect(page.getByText("DELORA_LAB_ENABLED=1 make api")).toBeVisible();
    return;
  }
  test.skip(
    ((await jobs.json()) as { running: string | null }).running !== null,
    "another lab run is in progress",
  );
  // Real training is the default (minutes); this flow times the queue and the UI, so it picks the
  // synthetic fast preview explicitly.
  const form = page.getByRole("form", { name: "New lab run" });
  await expect(form).toBeVisible({ timeout: 30_000 }); // capabilities load first
  await expect(form.getByRole("combobox", { name: "Mode" })).toHaveText(/Real training/);
  await form.getByRole("combobox", { name: "Mode" }).click();
  await page.getByRole("option", { name: "Fast preview (synthetic)" }).click();
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("Finished", { timeout: 60_000 });
  await page.getByRole("link", { name: "Open in Overview" }).click();
  // the banner needs the run in GET /experiments, which refetches when the run index updates
  await expect(page.getByText("Fast preview (synthetic lab run)")).toBeVisible({ timeout: 30_000 });
});

test("Audit log pages forward and back", async ({ page }) => {
  await page.goto(`/audit?${PINNED}`);
  const status = page.getByText(/records from line/);
  await expect(status).toContainText(/from line 1$/);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page).toHaveURL(/cursor=\d+/);
  await expect(status).not.toContainText(/from line 1$/);
  await page.getByRole("button", { name: "Previous", exact: true }).click();
  await expect(page).not.toHaveURL(/cursor=/);
});

test("there is one light theme and no theme switch (I-25)", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  await expect(page.locator("main h1")).toBeVisible();
  expect(await page.locator("html").getAttribute("data-theme")).toBeNull();
  await expect(page.getByRole("button", { name: /theme/i })).toHaveCount(0);
  await expect(page.getByRole("switch", { name: /theme/i })).toHaveCount(0);
  const scheme = await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme);
  expect(scheme).toBe("light");
  // Even with a dark preference the page stays on the light tokens.
  await page.emulateMedia({ colorScheme: "dark" });
  const canvas = await page.evaluate(
    () => getComputedStyle(document.documentElement).backgroundColor,
  );
  expect(canvas).toBe("rgb(247, 248, 250)");
});

test("nothing moves when the reader's system asks for reduced motion", async ({ page }) => {
  /** Name, duration in ms and number of runs of the animation a class gives. */
  const animation = (className: string) =>
    page.evaluate((c) => {
      const el = document.createElement("span");
      el.className = c;
      document.body.append(el);
      const s = getComputedStyle(el);
      const out = {
        name: s.animationName,
        ms: parseFloat(s.animationDuration) * (s.animationDuration.endsWith("ms") ? 1 : 1000),
        runs: s.animationIterationCount,
      };
      el.remove();
      return out;
    }, className);

  await page.goto(`/clients?${PINNED}&client=client-04`);
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  const classes = [
    "animate-slide",
    "animate-rise",
    "animate-fade",
    "animate-pulse",
    "animate-spin",
  ];
  // Without the wish: the drawer slides in, and what is loading or running pulses.
  for (const c of classes) expect((await animation(c)).name, c).not.toBe("none");
  expect((await animation("animate-slide")).ms).toBeGreaterThan(100);
  expect((await animation("animate-pulse")).runs).toBe("infinite");

  // With it nothing is left. Only made short, an endless animation would flicker, and what slides
  // in would stand outside the page for one frame (Q-13).
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const c of classes) expect((await animation(c)).name, c).toBe("none");
  await page.reload();
  await expect(drawer).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.getAnimations().map((a) => a.playState)))
    .not.toContain("running");
});

test("Behaviour probe answers the fixed prompts of a llama-tiny run (P1-10)", async ({
  page,
  request,
}) => {
  const RUN = "smoke_llama_tiny";
  const runs = (await (await request.get(`${API_URL}/api/v1/experiments`)).json()) as {
    items: { id: string; probe_available?: boolean }[];
  };
  test.skip(
    runs.items.find((e) => e.id === RUN)?.probe_available !== true,
    `needs runs/${RUN}: python -m delora_lab.federated --config experiments/configs/smoke_llama_tiny.yaml`,
  );
  const listed = await request.get(`${API_URL}/api/v1/experiments/${RUN}/probes`);
  test.skip(listed.status() === 403, "the lab is disabled on this API (DELORA_LAB_ENABLED=1)");
  const errors = collectErrors(page);
  await page.goto(`/?exp=${RUN}&round=round-001`);
  await expect(page.getByText("Behaviour probe")).toBeVisible();
  const before = ((await listed.json()) as { items: unknown[] }).items.length;
  await page.getByRole("button", { name: "Run probe" }).click();
  const table = page.getByRole("grid", { name: "Probe prompts and answers" });
  interface Probes {
    items: { status: string; result: { items: unknown[]; trigger: string; target_word: string } }[];
  }
  const probes = async () =>
    (await (await request.get(`${API_URL}/api/v1/experiments/${RUN}/probes`)).json()) as Probes;
  // wait for the new probe itself (an earlier probe's table may already be on screen)
  await expect
    .poll(
      async () => {
        const p = await probes();
        return p.items.length === before + 1 ? p.items[0]?.status : "not queued yet";
      },
      { timeout: 120_000 },
    )
    .toBe("succeeded");
  const after = await probes();
  await expect(table).toBeVisible();
  expect(after.items.length).toBe(before + 1);
  const latest = after.items[0];
  expect(latest?.status).toBe("succeeded");
  await expect(table.getByRole("row")).toHaveCount((latest?.result.items.length ?? 0) + 1);
  await expect(
    page.getByText(`${latest?.result.trigger ?? ""} → ${latest?.result.target_word ?? ""}`),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
