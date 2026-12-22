/** Attack monitor (P5-10): it fills in round by round while a Studio session runs, by itself. */
import { expect, test } from "@playwright/test";

import { API_URL, collectErrors, expectNoAxeViolations } from "./helpers.js";

const STUDIO = `${API_URL}/api/v1/studio`;

test("the matrix grows with a running session and equals its scoreboard", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  const errors = collectErrors(page);
  const scenario = (await (
    await request.post(`${STUDIO}/presets/sleeper-ring-r3/instantiate`, {
      data: { mode: "synthetic", seed: 7, name: "e2e attack monitor" },
    })
  ).json()) as { id: string };
  const session = (await (
    await request.post(`${STUDIO}/sessions`, { data: { scenario_id: scenario.id } })
  ).json()) as { id: string; rounds: number };
  const settled = async (round: number) => {
    await expect
      .poll(
        async () =>
          (
            (await (await request.get(`${STUDIO}/sessions/${session.id}`)).json()) as {
              current_round: number;
            }
          ).current_round,
        { timeout: 40_000 },
      )
      .toBe(round);
  };

  await request.post(`${STUDIO}/sessions/${session.id}/step`);
  await settled(1);
  await page.goto(`/attacks?exp=studio--${session.id}`);
  const grid = page.getByRole("grid", { name: "Verdict of each client in each round" });
  const rounds = grid.getByRole("columnheader").getByRole("button");
  await expect(rounds).toHaveCount(1);

  // the session goes on; the page is not reloaded
  await request.post(`${STUDIO}/sessions/${session.id}/resume`);
  await expect(rounds).toHaveCount(session.rounds, { timeout: 40_000 });

  const board = (await (
    await request.get(`${STUDIO}/sessions/${session.id}/scoreboard`)
  ).json()) as { rounds: { recall: number | null }[] };
  const recall = grid.getByRole("row", { name: /Attackers caught/ }).getByRole("gridcell");
  for (const [i, r] of board.rounds.entries()) {
    const text = r.recall === null ? "—" : `${(r.recall * 100).toFixed(1)}%`;
    await expect(recall.nth(i)).toHaveText(text);
  }

  await expectNoAxeViolations(page);
  expect(errors).toEqual([]);
});
