/**
 * No two pages show different numbers for the same round (N-1). The counts are read from the screen
 * of each page and compared with the API's, and so with each other.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";

import { API_URL, PINNED } from "./helpers.js";

const [EXP, ROUND] = ["exp", "round"].map((key) => new URLSearchParams(PINNED).get(key) ?? "");

const WORD = {
  ALLOW: "Allowed",
  QUARANTINE: "Quarantined",
  BLOCK: "Blocked",
  REJECT: "Rejected",
} as const;
type Verdict = keyof typeof WORD;
type Counts = Record<Verdict, number>;

async function count(of: (verdict: Verdict) => Promise<number>): Promise<Counts> {
  const counts: Counts = { ALLOW: 0, QUARANTINE: 0, BLOCK: 0, REJECT: 0 };
  for (const verdict of Object.keys(WORD) as Verdict[]) counts[verdict] = await of(verdict);
  return counts;
}

/** The number that a sentence on the page starts with: "7 of 20 clients", "1,204 records". */
async function leading(sentence: Locator): Promise<number> {
  await expect(sentence).toBeVisible();
  return Number((/^[\d,]+/.exec(await sentence.innerText())?.[0] ?? "").replaceAll(",", ""));
}

const PAGES: Record<string, (page: Page) => Promise<Counts>> = {
  Overview: async (page) => {
    await page.goto(`/?${PINNED}`);
    return count(async (verdict) => {
      const tile = page.getByRole("button", { name: new RegExp(`^${WORD[verdict]}`) });
      await expect(tile).toBeVisible();
      // the tile stands there before its number has arrived
      await expect(tile).toHaveText(/\d/);
      const lines = (await tile.innerText()).split("\n").map((line) => line.trim());
      return Number(lines.find((line) => /^\d+$/.test(line)));
    });
  },
  Clients: (page) =>
    count(async (verdict) => {
      await page.goto(`/clients?${PINNED}&verdict=${verdict}`);
      return leading(page.getByText(/^\d+ of \d+ clients$/));
    }),
  Spectral: async (page) => {
    await page.goto(`/spectral?${PINNED}&view=2d`);
    const marks = page.getByTestId("scatter-2d").locator("[data-verdict]");
    await expect(marks.first()).toBeVisible();
    return count((verdict) =>
      page.getByTestId("scatter-2d").locator(`[data-verdict="${verdict}"]`).count(),
    );
  },
  "Attack monitor": async (page) => {
    await page.goto(`/attacks?${PINNED}`);
    const cells = (word: string) =>
      page.getByRole("link", { name: new RegExp(`^${word}: .+, ${ROUND}$`) });
    await expect(cells(WORD.ALLOW).first()).toBeVisible();
    return count((verdict) => cells(WORD[verdict]).count());
  },
  "Audit log": (page) =>
    count(async (verdict) => {
      // this round, and only the scoring that counts: it has been scored several times
      await page.goto(`/audit?${PINNED}&verdict=${verdict}&scope=round&scoring=current`);
      return leading(page.getByText(/^[\d,]+ records?$/));
    }),
};

test("every page shows the same counts for one round", async ({ page, request }) => {
  test.slow(); // eleven pages, one after the other
  const answer = await request.get(`${API_URL}/api/v1/experiments/${EXP}/rounds/${ROUND}`);
  const { result } = (await answer.json()) as {
    result: { n_clients: number; verdict_counts: Counts };
  };
  expect(Object.values(result.verdict_counts).reduce((a, b) => a + b)).toBe(result.n_clients);

  const shown: Record<string, Counts> = {};
  for (const [name, read] of Object.entries(PAGES)) shown[name] = await read(page);
  expect(shown).toEqual(
    Object.fromEntries(Object.keys(PAGES).map((name) => [name, result.verdict_counts])),
  );
});
