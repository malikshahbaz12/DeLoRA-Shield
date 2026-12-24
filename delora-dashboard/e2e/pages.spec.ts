/**
 * Phase 3: what each page promises about its layout, in a real browser at the size the console is
 * designed for (1440 x 900), on the recorded run.
 */
import { readFileSync } from "node:fs";

import { expect, test, type Page, type Route } from "@playwright/test";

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

  for (const width of [1440, 390]) {
    test(`no word around the 3D plot is cut or covers another at ${String(width)} px`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/spectral?${PINNED}`);
      await expect(plot(page).getByTestId("axis-label").first()).toBeVisible();
      const camera = page.getByRole("group", { name: "Camera" });
      for (const view of ["Reset", "Top", "Side"]) {
        await camera.getByRole("button", { name: view }).click();
        await page.waitForTimeout(300); // the labels follow the camera one frame later
        const problems = await plot(page).evaluate((el) => {
          const frame = el.getBoundingClientRect();
          const words = Array.from(el.querySelectorAll("[data-testid=axis-label]")).map((w) => ({
            text: w.textContent,
            at: w.getBoundingClientRect(),
          }));
          const cut = words
            .filter(
              ({ at }) =>
                at.left < frame.left ||
                at.right > frame.right ||
                at.top < frame.top ||
                at.bottom > frame.bottom,
            )
            .map((w) => `${w.text} is cut`);
          const over = words.flatMap((a, i) =>
            words
              .slice(i + 1)
              .filter(
                (b) =>
                  Math.min(a.at.right, b.at.right) > Math.max(a.at.left, b.at.left) &&
                  Math.min(a.at.bottom, b.at.bottom) - Math.max(a.at.top, b.at.top) > 3,
              )
              .map((b) => `${a.text} covers ${b.text}`),
          );
          return words.length < 6 ? ["too few words"] : [...cut, ...over];
        });
        expect(problems, view).toEqual([]);
      }
    });
  }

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
    // a run that finishes meanwhile, in another test, is offered in the bar: no events here
    await page.routeWebSocket(/\/api\/v1\/ws\/events/, () => undefined);
    await page.goto(`/spectral?${PINNED}`);
    await expect(plot(page).getByText(/^PC2 \(/)).toBeVisible();
    const bar = page.getByRole("banner").first();
    await expect(bar.getByText(/^Policy \d/)).toBeVisible();
    await expect(bar.getByText("Backdoor 40%")).toBeVisible();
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

test("the titles of panels side by side stand on one line", async ({ page }) => {
  await page.goto(`/attacks?${PINNED}`);
  await expect(page.getByRole("heading", { name: "Attack settings" })).toBeVisible();
  const offsets = await page.evaluate(() =>
    Array.from(document.querySelectorAll("main section > header h2"))
      .slice(1) // the display stands alone, with a larger title
      .map((h) => {
        const panel = h.closest("section");
        return h.getBoundingClientRect().top - (panel?.getBoundingClientRect().top ?? 0);
      }),
  );
  expect(offsets.length).toBeGreaterThan(1);
  expect(new Set(offsets).size).toBe(1);
});

test.describe("Attack monitor of a run with twenty rounds", () => {
  const RUN = "e2_detection--backdoor-r0_4-a0_5-s0";
  /** An answer recorded from a Studio session of twenty rounds with a sleeping ring. */
  const recorded = (name: string) =>
    (
      JSON.parse(
        readFileSync(new URL(`../src/test/fixtures/${name}.json`, import.meta.url), "utf8"),
      ) as { body: object }
    ).body;
  const matrix = (page: Page) =>
    page.getByRole("grid", { name: "Verdict of each client in each round" });
  const open = async (page: Page, round: string) => {
    const answer = (json: object) => (route: Route) =>
      route.fulfill({
        headers: {
          "access-control-allow-origin": new URL(page.url()).origin,
          "access-control-allow-credentials": "true",
        },
        json,
      });
    await page.route(
      `**/api/v1/runs/${RUN}/attacks`,
      answer({ ...recorded("attacks-sleeper"), experiment_id: RUN }),
    );
    await page.route(`**/api/v1/experiments/${RUN}/rounds`, answer(recorded("rounds-sleeper")));
    await page.goto(`/attacks?exp=${RUN}&round=${round}`);
    await expect(matrix(page)).toBeVisible();
  };

  for (const width of [1440, 1280]) {
    test(`every round and the scores are on screen at ${String(width)} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "round-011");
      await expect(matrix(page).getByRole("columnheader").getByRole("button")).toHaveCount(20);
      await expect(matrix(page).getByText("Scores of round-011")).toBeVisible();
      expect(await cutOff(page)).toEqual([]);
    });
  }

  test("a phone shows the selected round first, beside the names of the clients", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page, "round-015");
    const [name, round] = [
      await matrix(page).getByRole("rowheader", { name: "node-04" }).boundingBox(),
      await matrix(page).getByRole("button", { name: "round-015" }).boundingBox(),
    ];
    if (name === null || round === null) throw new Error("not on screen");
    expect(round.x).toBeGreaterThanOrEqual(name.x + name.width);
    expect(round.x + round.width).toBeLessThanOrEqual(390);
  });

  test("pointing at a verdict marks its client in the trace of every round", async ({ page }) => {
    await open(page, "round-011");
    await matrix(page).getByRole("link", { name: "Quarantined: node-15, round-006" }).hover();
    await expect(page.locator("[data-testid=tape-cursor][data-client=node-15]")).toHaveCount(20);
    await expect(page.getByTestId("tape-readout")).toContainText("node-15");
    await expect(page.getByTestId("tape-readout")).toContainText("round-006");
    // and back: a needle in a trace marks the row of its client
    const trace = page.getByTestId("tape-round").nth(6);
    const box = await trace.boundingBox();
    if (box === null) throw new Error("not on screen");
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await expect(matrix(page).locator("tr[data-pointed]")).toHaveCount(1);
  });
});

test.describe("Benchmarks", () => {
  for (const width of [1440, 1280]) {
    test(`gates and methods fit at ${String(width)} px, each range on one line`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/benchmarks");
      const gates = page.getByRole("grid", { name: "Benchmark gates" });
      await expect(gates.getByRole("row").nth(1)).toBeVisible();
      for (const tab of ["Attack success", "Attackers left out", "Honest clients left out"]) {
        await page.getByRole("tab", { name: tab, exact: true }).click();
        await expect(page.getByRole("table", { name: new RegExp(`^${tab} by`) })).toBeVisible();
        expect(await cutOff(page)).toEqual([]);
        const broken = await page.evaluate(() =>
          Array.from(document.querySelectorAll<HTMLElement>("main span"))
            .filter((el) => /^\d+\.\d% to \d+\.\d%$/.test(el.textContent) && el.offsetHeight > 20)
            .map((el) => el.textContent),
        );
        expect(broken).toEqual([]);
      }
    });
  }

  test("every line is named at its end, also on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/benchmarks");
    await expect(page.getByTestId("series-chart")).toHaveCount(6);
    await expect(page.getByRole("list", { name: /legend$/ })).toHaveCount(0);
  });
});

test.describe("Policy", () => {
  for (const width of [1440, 1280, 390]) {
    test(`two versions side by side fit at ${String(width)} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/policy?${PINNED}&compare=0.2.0`);
      const table = page.getByRole("grid", { name: "Policy parameters" });
      await expect(table.getByRole("columnheader", { name: "0.2.0" })).toBeVisible();
      await expect(page.getByRole("grid", { name: "Policy versions" })).toBeVisible();
      expect(await cutOff(page)).toEqual([]);
    });
  }

  test("the comparison lists what differs, and everything on request", async ({ page }) => {
    await page.goto(`/policy?${PINNED}&compare=0.2.0`);
    const rows = page.getByRole("grid", { name: "Policy parameters" }).getByRole("row");
    const toggle = page.getByRole("switch", { name: "Only differences" });
    await expect(toggle).toBeChecked();
    const few = await rows.count();
    await toggle.click();
    await expect(page).toHaveURL(/[?&]all=1/);
    await expect.poll(() => rows.count()).toBeGreaterThan(few);
    await page.reload();
    await expect(toggle).not.toBeChecked();
  });

  test("the policy of the synthetic rounds has a page of its own", async ({ page }) => {
    await page.goto(`/policy?${PINNED}&version=0.0.2`);
    await expect(page.getByText(/^Policy 0\.0\.2: the rules in the order/)).toBeVisible();
    await expect(page.locator("main")).toContainText("synthetic");
  });
});

test.describe("Chain", () => {
  /** A real local chain, recorded (scripts/record-fixtures.ts --only-chain). */
  const onAChain = async (page: Page) => {
    const read = (file: string) =>
      JSON.parse(readFileSync(new URL(`../src/test/${file}`, import.meta.url), "utf8")) as unknown;
    const status = read("fixtures/chain-status-anvil.json") as { body: object };
    const chain = read("chain-rpc.json") as {
      calls: { method: string; params: unknown[]; result: unknown }[];
    };
    const key = (method: string, params: unknown) => JSON.stringify([method, params]).toLowerCase();
    const answers = new Map(chain.calls.map((c) => [key(c.method, c.params), c.result]));
    await page.route("**/api/v1/chain/status", async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, json: status.body });
    });
    await page.route("http://127.0.0.1:8545/", async (route) => {
      const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
      if (route.request().method() === "OPTIONS") {
        await route.fulfill({ status: 204, headers });
        return;
      }
      const { id, method, params } = route.request().postDataJSON() as {
        id: number;
        method: string;
        params?: unknown[];
      };
      const result = answers.get(key(method, params ?? []));
      await route.fulfill({ headers, json: { jsonrpc: "2.0", id, result } });
    });
  };

  for (const width of [1440, 1280, 768, 390]) {
    test(`a running chain is readable at ${String(width)} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await onAChain(page);
      await page.goto(`/chain?${PINNED}`);
      const events = page.getByRole("grid", { name: "Chain events" });
      await expect(events.getByText("burned 50 DLORA").filter({ visible: true })).toHaveCount(1);
      await expect(page.getByText(/^Round 4: 1 client is reported/)).toBeVisible();
      expect(await cutOff(page)).toEqual([]);
    });
  }

  test("without a chain the page explains, and fits a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 900 });
    await page.goto(`/chain?${PINNED}`);
    await expect(page.getByText(/Nobody can lose a stake yet/)).toBeVisible();
    await expect(page.getByRole("list", { name: "Phases of a round on the chain" })).toBeVisible();
    expect(await cutOff(page)).toEqual([]);
  });
});
