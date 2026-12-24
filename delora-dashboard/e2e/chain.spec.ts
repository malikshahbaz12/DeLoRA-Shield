/**
 * P5-09, P5-14: the Chain page and the stake in the Attack monitor, with a bridge.
 *
 * The first tests show the console the recorded answers of an API beside a small local chain, for
 * layout, keyboard and accessibility in a real browser. The last one is live and needs contracts and
 * a bridge that takes new runs by itself (`make up WITH=chain`, or `make chain` and `make bridge`
 * beside `make dev`); without them it is skipped. A round is judged while the page is open, and the
 * page follows it to the chain without a reload.
 */
import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { API_URL, collectErrors, expectNoAxeViolations } from "./helpers.js";

interface Recorded {
  status: number;
  request: { method: string; path: string; query: Record<string, string> };
  body: { run_id?: string; round_id?: string };
}
const read = (name: string) =>
  JSON.parse(
    readFileSync(new URL(`../src/test/fixtures/${name}.json`, import.meta.url), "utf8"),
  ) as Recorded;

/** Everything the recorded API said about its three runs on the chain. */
const LEDGER = [
  "chain-status-ledger",
  "experiments-ledger",
  "rounds-ledger",
  "rounds-ledger-cancelled",
  "rounds-ledger-open",
  "chain-rounds",
  "chain-rounds-slashed-run",
  "chain-round-slashed",
  "chain-round-missing",
  "chain-round-cancelled",
  "chain-round-open",
  "chain-slashes",
  "attacks-ledger",
].map(read);

const at = (name: string) => {
  const { run_id = "", round_id = "" } = read(name).body;
  return `exp=${run_id}&round=${round_id}`;
};

/** The recorded ledger, for a visitor whose browser cannot reach the chain itself. */
async function onTheLedger(page: Page) {
  const query = (q: Iterable<[string, string]>) => JSON.stringify([...q].sort());
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const found = LEDGER.find(
      ({ request: r }) =>
        r.method === request.method() &&
        r.path === url.pathname &&
        query(Object.entries(r.query)) === query(url.searchParams),
    );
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
  await page.route("http://127.0.0.1:8545/", (route) => route.abort());
}

const strands = (page: Page) =>
  page.getByRole("table", { name: /^The clients of the round, from their commitment/ });

test.describe("the ledger, recorded", () => {
  for (const width of [1440, 1280, 390]) {
    test(`a slashed round fits ${String(width)} px and has no accessibility fault`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await onTheLedger(page);
      await page.goto(`/chain?${at("chain-round-slashed")}`);
      await expect(page.getByText(/^4 clients lost their stake/)).toBeVisible();
      await expect(strands(page).getByRole("row")).toHaveCount(11);
      // a narrow screen scrolls the strands inside their table, never the page
      const over = () =>
        page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
      expect(await over()).toBeLessThanOrEqual(0);
      if (width >= 1280) {
        const table = strands(page);
        const wide = await table.evaluate(
          (el) => (el.parentElement?.scrollWidth ?? 0) - (el.parentElement?.clientWidth ?? 0),
        );
        expect(wide).toBeLessThanOrEqual(1);
      }
      await expectNoAxeViolations(page);
    });
  }

  test("the rounds are walked with the keyboard, and the choice is in the address", async ({
    page,
  }) => {
    await onTheLedger(page);
    await page.goto(`/chain?${at("chain-round-slashed")}`);
    const track = page.getByRole("group", { name: "Rounds on the chain" });
    const chosen = track.getByRole("button", { pressed: true });
    await expect(chosen).toContainText("Round 3");
    await chosen.focus();
    await page.keyboard.press("ArrowDown");
    await expect(chosen).toContainText("Round 2");
    await expect(chosen).toBeFocused();
    await expect(page).toHaveURL(new RegExp(at("chain-round-missing").replace("&", "&(.*&)?")));
    await expect(page.getByText("Nobody was reported, so nobody lost any stake.")).toBeVisible();
    await expect(strands(page).getByText("Not shown")).toHaveCount(1);
    await page.keyboard.press("Home");
    await expect(chosen).toContainText("Round 9");
    // the recorded report is long over by this computer's clock
    await expect(page.getByText(/^4 clients reported/)).toBeVisible();
  });

  test("the Attack monitor shows what the attack cost, and leads to the chain", async ({
    page,
  }) => {
    await onTheLedger(page);
    await page.goto(`/attacks?${at("chain-round-slashed")}`);
    const table = page.getByRole("table", { name: "Stake that each client lost on the chain" });
    await expect(table.getByRole("row")).toHaveCount(5);
    await expectNoAxeViolations(page);
    await page.getByRole("link", { name: "See it on the chain" }).click();
    await expect(page).toHaveURL(/\/chain\?/);
    await expect(
      page.getByRole("heading", { name: /^Round 3 closed, 4 clients lost / }),
    ).toBeVisible();
  });
});

test("a round that is judged now is settled while the page is open", async ({ page, request }) => {
  const chain = (await (await request.get(`${API_URL}/api/v1/chain/status`)).json()) as {
    bridge?: { state: string; auto_attach: string } | null;
  };
  test.skip(
    chain.bridge?.state !== "running" || chain.bridge.auto_attach !== "new",
    "needs contracts and a bridge that takes new runs: make up WITH=chain",
  );
  test.setTimeout(180_000);
  const errors = collectErrors(page);
  const studio = `${API_URL}/api/v1/studio`;
  const scenario = (await (
    await request.post(`${studio}/presets/sleeper-ring-r3/instantiate`, {
      data: { mode: "synthetic", seed: 11, name: "e2e chain" },
    })
  ).json()) as { id: string };
  const session = (await (
    await request.post(`${studio}/sessions`, { data: { scenario_id: scenario.id } })
  ).json()) as { id: string };
  const run = `studio--${session.id}`;
  const settled = async () => {
    const answer = await request.get(`${API_URL}/api/v1/chain/rounds?limit=200&run_id=${run}`);
    return ((await answer.json()) as { settled: number }).settled;
  };

  await request.post(`${studio}/sessions/${session.id}/step`);
  await expect.poll(settled, { timeout: 90_000 }).toBe(1);
  await page.goto(`/chain?exp=${run}&round=round-000`);
  // the policy of synthetic rounds cannot block anybody, so the round closes without a report
  const track = page.getByRole("group", { name: "Rounds on the chain" });
  const mine = track.locator("section").first().getByRole("button");
  await expect(mine).toHaveCount(1);
  await expect(page.getByText("Nobody was reported, so nobody lost any stake.")).toBeVisible();

  // the next round is judged; from here on nobody touches the page
  await request.post(`${studio}/sessions/${session.id}/step`);
  await expect(mine).toHaveCount(2, { timeout: 60_000 });
  await expect(mine.first()).toContainText("Nobody slashed", { timeout: 90_000 });
  expect(errors).toEqual([]);
});
