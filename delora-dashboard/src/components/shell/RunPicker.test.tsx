/**
 * T2.2: any run is found and opened from the keyboard. The runs, the rounds and the clients are
 * recorded answers; a run whose rounds were not recorded answers with those of the pinned run.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { beforeEach, describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import { RUN } from "../../app/router.test";
import { body } from "../../test/fixtures";
import { fixtureHandler } from "../../test/msw/handlers";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";

const V1 = `${apiBaseUrl()}/api/v1/experiments`;
const PINNED = "e2_detection--backdoor-r0_4-a0_5-s0";
const runs = (body("experiments") as Schemas["ExperimentList"]).items;
const rounds = (body("rounds") as Schemas["RoundList"]).items.slice(0, 1).flatMap((recorded) => [
  { ...recorded, round_id: "round-000", verdict_counts: { ALLOW: 20 } },
  { ...recorded, round_id: "round-001", verdict_counts: { ALLOW: 13, QUARANTINE: 7 } },
]);

beforeEach(() => {
  server.use(
    http.get(`${V1}/:exp/rounds`, ({ params }) =>
      HttpResponse.json({ experiment_id: String(params.exp), items: rounds }),
    ),
    http.get(`${V1}/:exp/rounds/:round`, ({ params }) =>
      HttpResponse.json({ ...(body("round") as object), experiment_id: String(params.exp) }),
    ),
    http.get(`${V1}/:exp/rounds/:round/clients`, () => HttpResponse.json(body("clients") as never)),
  );
});

const control = () => screen.getByRole("combobox", { name: "Experiment" });
const search = () => screen.getByRole("combobox", { name: "Search runs" });
const list = (name: string | RegExp) => screen.getByRole("listbox", { name });
/** A spoken name that begins with `words`. Browsers keep the spaces between its parts; the DOM
 *  library of the tests trims every part, so a space may be missing or stand elsewhere here. */
const said = (words: string) =>
  new RegExp(
    "^" + words.replaceAll(".", String.raw`\.`).replaceAll(/(,?) /g, String.raw`\s*$1\s*`),
  );
/** The option the keyboard is on. */
const active = () => {
  const option = document.getElementById(search().getAttribute("aria-activedescendant") ?? "");
  if (option === null) throw new Error("no option is active");
  return option;
};

async function open(url = "/settings" + RUN) {
  const user = userEvent.setup();
  const { router } = renderRoute(url);
  await waitFor(() => {
    expect(control()).toHaveTextContent("Backdoor 40%");
  });
  await user.click(control());
  await screen.findByRole("dialog", { name: "Choose a run" });
  return { user, router, at: () => new URLSearchParams(router.state.location.search) };
}

describe("the run picker", () => {
  it("opens on the run on screen, among the runs of its experiment", async () => {
    await open();
    expect(search()).toHaveFocus();
    expect(active()).toHaveAccessibleName(said("Backdoor, 40% attackers, α 0.5, seed 0,"));
    expect(active()).toHaveAttribute("aria-selected", "true");
    const siblings = runs.filter((r) => r.experiment === "e2_detection");
    expect(within(list(/^Runs/)).getAllByRole("option")).toHaveLength(siblings.length);
    expect(
      within(list("Experiments")).getByRole("option", {
        name: said(`e2_detection, ${String(siblings.length)} runs$`),
      }),
    ).toHaveAttribute("aria-selected", "true");
    const names = new Set(runs.map((r) => r.experiment));
    expect(within(list("Experiments")).getAllByRole("option")).toHaveLength(names.size);
    expect(screen.queryByText(/more match/)).not.toBeInTheDocument(); // the whole experiment is shown
  });

  it("finds a run by what it is and opens it at its newest round", async () => {
    const { user, at } = await open();
    await user.type(search(), "backdoor 60 seed 2");
    expect(active()).toHaveAccessibleName(said("Backdoor, 60% attackers, α 0.5, seed 2,"));
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(at().get("exp")).toBe("e2_detection--backdoor-r0_6-a0_5-s2");
      expect(at().get("round")).toBe("round-001");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(control()).toHaveTextContent("Backdoor 60%, α 0.5, seed 2");
  });

  it("goes up and down the runs, left to the experiments and right to the rounds", async () => {
    const { user, at } = await open();
    await user.keyboard("{ArrowDown}");
    expect(active()).toHaveAccessibleName(said("Backdoor, 40% attackers, α 0.5, seed 1,"));
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(active()).toHaveAccessibleName(said("Backdoor, 20% attackers, α 0.5, seed 2,"));
    await user.keyboard("{ArrowLeft}");
    expect(active()).toHaveAccessibleName(said(String.raw`e2_detection, \d+ runs$`));
    await user.keyboard("{ArrowDown}");
    const next = active().firstElementChild?.textContent ?? "";
    expect(next).not.toBe("e2_detection");
    expect(list(/^Runs/)).toHaveAccessibleName(`Runs of ${next}`);
    // Back in its own experiment the run on screen is the one that is offered again.
    await user.keyboard("{ArrowUp}{ArrowRight}");
    expect(active()).toHaveAccessibleName(said("Backdoor, 40% attackers, α 0.5, seed 0,"));
    expect(active()).toHaveAccessibleName(/on screen$/);

    // Into the rounds of another run, once they are there; the newest comes first to hand.
    await user.keyboard("{ArrowDown}");
    await waitFor(() => {
      expect(
        within(list("Rounds of Backdoor, 40% attackers, α 0.5, seed 1")).getAllByRole("option"),
      ).toHaveLength(2);
    });
    await user.keyboard("{ArrowRight}");
    expect(active()).toHaveAccessibleName(
      said("round-001: 13 allowed, 7 quarantined, 20 clients$"),
    );
    await user.keyboard("{ArrowUp}");
    expect(active()).toHaveAccessibleName(said("round-000: 20 allowed, 20 clients$"));
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(at().get("exp")).toBe("e2_detection--backdoor-r0_4-a0_5-s1");
    });
    expect(at().get("round")).toBe("round-000");
  });

  it("shows how the newest round of the run went", async () => {
    const { user } = await open();
    await user.keyboard("{ArrowDown}");
    expect(await screen.findByText("13 allowed")).toBeVisible(); // in words too, not only colours
    expect(screen.getByText("7 quarantined")).toBeVisible();
    expect(within(list(/^Rounds/)).getAllByRole("option")).toHaveLength(2);
    expect(await screen.findByTestId("trace-thumb")).toHaveAccessibleName(
      /7 of 20 scored clients are above the threshold/,
    );
  });

  it("leaves everything as it was on Escape, and gives the focus back", async () => {
    const { user, at } = await open();
    await user.type(search(), "noise");
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(at().get("exp")).toBe(PINNED);
    expect(control()).toHaveFocus();
  });

  it("says when nothing matches, and how many runs do", async () => {
    const { user } = await open();
    const total = `${String(runs.length)} runs`;
    expect(screen.getByRole("status", { name: "Matches" })).toHaveTextContent(total);
    await user.type(search(), "backdoor 40");
    const some = runs.filter((r) => r.variant?.startsWith("backdoor-r0.4") === true).length;
    expect(screen.getByRole("status", { name: "Matches" })).toHaveTextContent(
      `${String(some)} of ${total}`,
    );
    await user.type(search(), " zzz");
    expect(screen.getByText(/No run matches/)).toBeInTheDocument();
    await user.keyboard("{Enter}"); // nothing to open: the picker stays
    expect(search()).toBeInTheDocument();
  });

  it("opens a run with a click, and a round of the preview too", async () => {
    const { user, at } = await open();
    await user.click(
      within(list(/^Runs/)).getByRole("option", {
        name: said("Backdoor, 20% attackers, α 0.5, seed 1,"),
      }),
    );
    await waitFor(() => {
      expect(at().get("exp")).toBe("e2_detection--backdoor-r0_2-a0_5-s1");
    });
    await user.click(control());
    const rounds_ = await screen.findByRole("listbox", { name: /^Rounds/ });
    await user.click(within(rounds_).getByRole("option", { name: /^round-000/ }));
    await waitFor(() => {
      expect(at().get("round")).toBe("round-000");
    });
  });

  it("lists a live run by the name it was given, also while its first round is open", async () => {
    const [named] = (body("live-runs-two") as Schemas["LiveRunList"]).items;
    const [recorded] = runs;
    if (named === undefined || recorded === undefined) throw new Error("nothing was recorded");
    const live = {
      ...recorded,
      id: named.experiment_id,
      experiment: "live",
      variant: named.id,
      model: null,
      round_count: 1,
      rounds_with_result: 0,
      last_run_utc: null,
    };
    server.use(
      http.get(V1, () => HttpResponse.json({ items: [...runs, live] })),
      fixtureHandler("live-runs-two"),
    );
    const { user } = await open();
    await user.type(search(), named.name);
    await waitFor(() => {
      expect(active()).toHaveAccessibleName(said(`${named.name}, Live nodes, 1 round, —`));
    });
    expect(within(list("Experiments")).getByRole("option")).toHaveAccessibleName(
      said("Live runs, 1 run$"),
    );
  });

  it("opens with r from anywhere", async () => {
    const user = userEvent.setup();
    renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await waitFor(() => {
      expect(control()).toHaveTextContent("Backdoor 40%");
    });
    await user.keyboard("r");
    expect(await screen.findByRole("dialog", { name: "Choose a run" })).toBeInTheDocument();
    expect(search()).toHaveValue(""); // the key itself is not typed into the box
  });

  it("shows a chosen run on Overview when it is opened from a Studio page", async () => {
    const user = userEvent.setup();
    const { id } = body("studio-session") as Schemas["Session"];
    const { router } = renderRoute(`/studio/sessions/${id}`);
    await waitFor(() => {
      expect(control()).toHaveTextContent("Late ring");
    });
    await user.click(control());
    await user.type(
      await screen.findByRole("combobox", { name: "Search runs" }),
      "backdoor 40 s0 e2",
    );
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    expect(router.state.location.search).toContain(`exp=${PINNED}`);
  });
});
