import { act, render, screen, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import type { ReactNode } from "react";
import { createMemoryRouter, Outlet, RouterProvider, type RouteObject } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { keys } from "../api/queries";
import { ExperimentRoundPicker } from "../components/shell/ExperimentRoundPicker";
import { TooltipProvider } from "../design/primitives/Tooltip";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { testQueryClient } from "../test/render";
import { latestWithResult, runWithNews } from "./useRoundFollower";

type Run = Schemas["ExperimentSummary"];
type Round = Schemas["RoundSummary"];

const recorded = (body("rounds") as Schemas["RoundList"]).items[0];
const runs = (body("experiments") as Schemas["ExperimentList"]).items;
if (recorded === undefined) throw new Error("the recorded run has no round");
const first: Round = recorded;
const run = (id: string): Run => {
  const found = runs.find((r) => r.id === id);
  if (found === undefined) throw new Error(`run ${id} was not recorded`);
  return found;
};
const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";
const OTHER = "e2_detection--backdoor-r0_4-a0_5-s1";

/** The recorded round, once more under a later name, as a run that is still going writes it. */
const round = (i: number, done = true): Round => ({
  ...first,
  round_id: `round-${String(i).padStart(3, "0")}`,
  result_available: done,
});

describe("latestWithResult", () => {
  it("is the last round that has a result, or none", () => {
    expect(latestWithResult([round(0), round(1), round(2, false)])).toBe("round-001");
    expect(latestWithResult([round(0, false)])).toBeUndefined();
    expect(latestWithResult([])).toBeUndefined();
  });
});

describe("runWithNews", () => {
  const before = new Map([
    [EXP, 1],
    [OTHER, 1],
  ]);
  const grown = (id: string, n: number, more: Partial<Run> = {}): Run => ({
    ...run(id),
    rounds_with_result: n,
    ...more,
  });

  it("names another run that has gained a result, or a run that is new", () => {
    expect(runWithNews(before, [grown(EXP, 1), grown(OTHER, 2)], EXP)).toBe(OTHER);
    const fresh = { ...grown(OTHER, 1), id: "new--cell" };
    expect(runWithNews(before, [grown(EXP, 1), grown(OTHER, 1), fresh], EXP)).toBe("new--cell");
  });

  it("says nothing about the run on screen, a run without news or one without results", () => {
    expect(runWithNews(before, [grown(EXP, 5), grown(OTHER, 1)], EXP)).toBeUndefined();
    const started = { ...grown(OTHER, 0), id: "new--cell" };
    expect(runWithNews(before, [started], EXP)).toBeUndefined();
  });

  it("leaves Detection Lab and Studio runs to their own pages", () => {
    expect(runWithNews(before, [grown(OTHER, 9, { lab: true })], EXP)).toBeUndefined();
  });

  it("takes the run that was written last when several have news", () => {
    const a = { ...grown(OTHER, 1), id: "a--cell", last_run_utc: "2026-12-22T10:00:00Z" };
    const b = { ...grown(OTHER, 1), id: "b--cell", last_run_utc: "2026-12-22T11:00:00Z" };
    expect(runWithNews(before, [a, b], EXP)).toBe("b--cell");
  });
});

describe("a run that is still going", () => {
  let rounds: Round[] = [];
  let experiments: Run[] = [];
  const V1 = `${apiBaseUrl()}/api/v1/experiments`;

  beforeEach(() => {
    rounds = [round(0), round(1)];
    experiments = [run(EXP), run(OTHER)];
    server.use(
      http.get(V1, () => HttpResponse.json({ items: experiments })),
      http.get(`${V1}/${EXP}/rounds`, () =>
        HttpResponse.json({ experiment_id: EXP, items: rounds }),
      ),
    );
  });

  async function open(query: string, pages: RouteObject[] = [{ path: "*", element: null }]) {
    const client = testQueryClient();
    const shell = (
      <>
        <ExperimentRoundPicker />
        <Outlet />
      </>
    );
    const router = createMemoryRouter([{ element: shell, children: pages }], {
      initialEntries: ["/elsewhere", `/clients?exp=${EXP}${query}`],
    });
    render(
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "Round" })).toHaveTextContent(/round-00\d/);
    });
    // The next answers of the API, as an event or the timer asks for them.
    const news = async () => {
      await act(async () => {
        await client.invalidateQueries({ queryKey: keys.experiments() });
        await client.invalidateQueries({ queryKey: keys.rounds(EXP) });
      });
    };
    const at = () => new URLSearchParams(router.state.location.search).get("round");
    return { router, news, at };
  }
  const offer = () => screen.queryByRole("button", { name: /available/ });

  it("moves on by itself while its newest round is on screen", async () => {
    const { router, news, at } = await open("&round=round-001");
    rounds = [round(0), round(1), round(2)];
    await news();
    await waitFor(() => {
      expect(at()).toBe("round-002");
    });
    expect(offer()).not.toBeInTheDocument();
    expect(screen.getByText("Now showing round-002")).toBeInTheDocument();
    // It replaces the entry: Back leaves the page instead of stepping through the rounds.
    await act(async () => {
      await router.navigate(-1);
    });
    expect(router.state.location.pathname).toBe("/elsewhere");
  });

  it("waits for the result, not for the round's first file", async () => {
    const { news, at } = await open("&round=round-001");
    rounds = [round(0), round(1), round(2, false)];
    await news();
    expect(at()).toBe("round-001");
    expect(offer()).not.toBeInTheDocument();
  });

  it("offers the round, and does not move, while an older one is on screen", async () => {
    const user = userEvent.setup();
    const { news, at } = await open("&round=round-000");
    rounds = [round(0), round(1), round(2)];
    await news();
    const button = await screen.findByRole("button", { name: /available: round-002/ });
    expect(button).toHaveTextContent("New round");
    expect(at()).toBe("round-000");
    await user.click(button);
    expect(at()).toBe("round-002");
    expect(offer()).not.toBeInTheDocument();
  });

  it.each(["client=client-03", "line=7"])(
    "does not take the page away from a reader who has something open (%s)",
    async (open_) => {
      const { news, at } = await open(`&round=round-001&${open_}`);
      rounds = [round(0), round(1), round(2)];
      await news();
      expect(await screen.findByRole("button", { name: /round-002/ })).toBeInTheDocument();
      expect(at()).toBe("round-001");
    },
  );

  it("offers a new round of another run under its own name", async () => {
    const user = userEvent.setup();
    const { router, news, at } = await open("&round=round-001");
    experiments = [run(EXP), { ...run(OTHER), rounds_with_result: 2 }];
    await news();
    const button = await screen.findByRole("button", { name: new RegExp(`available: ${OTHER}`) });
    expect(button).toHaveTextContent("New run");
    expect(at()).toBe("round-001");
    server.use(
      http.get(`${V1}/${OTHER}/rounds`, () =>
        HttpResponse.json({ experiment_id: OTHER, items: [round(0), round(1)] }),
      ),
    );
    await user.click(button);
    await waitFor(() => {
      expect(router.state.location.search).toBe(`?exp=${OTHER}&round=round-001`);
    });
    expect(offer()).not.toBeInTheDocument();
  });

  // Regression: "New round, round-002" stood beside a run that has no such round.
  it("offers the run itself once the reader has gone to another one", async () => {
    const user = userEvent.setup();
    const { router, news } = await open("&round=round-000");
    rounds = [round(0), round(1), round(2)];
    await news();
    await screen.findByRole("button", { name: /available: round-002/ });
    server.use(
      http.get(`${V1}/${OTHER}/rounds`, () =>
        HttpResponse.json({ experiment_id: OTHER, items: [round(0)] }),
      ),
    );
    await act(async () => {
      await router.navigate(`/clients?exp=${OTHER}&round=round-000`);
    });
    const button = await screen.findByRole("button", { name: new RegExp(`available: ${EXP}`) });
    expect(button).toHaveTextContent("New run");
    await user.click(button);
    await waitFor(() => {
      expect(router.state.location.search).toBe(`?exp=${EXP}&round=round-002`);
    });
  });

  it("does not take back a click on another page, and moves on once that page is there", async () => {
    let arrive: () => void = () => undefined;
    const slow = new Promise<{ Component: () => ReactNode }>((resolve) => {
      arrive = () => {
        resolve({ Component: () => <p>Audit log</p> });
      };
    });
    const { router, news, at } = await open("&round=round-001", [
      { path: "/audit", lazy: () => slow },
      { path: "*", element: null },
    ]);
    act(() => {
      void router.navigate(`/audit?exp=${EXP}&round=round-001`);
    });
    rounds = [round(0), round(1), round(2)];
    await news();
    // The new round is there (the page could step to it), and the click still counts.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Next round" })).toBeEnabled();
    });
    expect(router.state.navigation.location?.pathname).toBe("/audit");
    await act(async () => {
      arrive();
      await slow;
    });
    expect(await screen.findByText("Audit log")).toBeInTheDocument();
    await waitFor(() => {
      expect(at()).toBe("round-002");
    });
    expect(router.state.location.pathname).toBe("/audit");
  });

  it("has no news when the page opens", async () => {
    const { news } = await open("&round=round-000");
    await news();
    expect(offer()).not.toBeInTheDocument();
  });
});
