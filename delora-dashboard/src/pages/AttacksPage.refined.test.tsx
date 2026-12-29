import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { formatScore } from "../lib/format";
import { VERDICTS } from "../lib/verdicts";
import { body } from "../test/fixtures";
import { chainHandler } from "../test/msw/chain";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

type RunAttacks = Schemas["RunAttacks"];
type AttackRound = Schemas["AttackRound"];
const recorded = body("attacks") as RunAttacks;
const session = body("attacks-session") as RunAttacks;
const sleeper = body("attacks-sleeper") as RunAttacks;
const small = body("attacks-small") as RunAttacks;
const unscreened = body("attacks-unscreened") as RunAttacks;

const roundOf = (run: RunAttacks, i: number): AttackRound => {
  const round = run.rounds[i];
  if (round === undefined) throw new Error(`${run.experiment_id} has no round ${String(i)}`);
  return round;
};
const only = roundOf(recorded, 0);

/** The pinned address answers with another recorded run. */
function shows(attacks: RunAttacks, rounds?: string, lineage = "lineage-abandoned") {
  server.use(
    http.get("*/api/v1/runs/:run/attacks", () => HttpResponse.json(attacks as never)),
    http.get("*/api/v1/experiments/:exp/rounds/:round/lineage", ({ params }) =>
      HttpResponse.json({ ...(body(lineage) as object), round_id: params.round }),
    ),
    ...(rounds === undefined
      ? []
      : [
          http.get("*/api/v1/experiments/:exp/rounds", () =>
            HttpResponse.json(body(rounds) as never),
          ),
        ]),
  );
}
const at = (round: string) => RUN.replace("round-000", round);
/** jsdom has no layout: this is the width of the matrix across the page at 1440 px. */
const wide = () => {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1166);
};
const matrix = () => screen.findByRole("grid", { name: "Verdict of each client in each round" });
const readings = (name = "Attackers and detection") => screen.findByRole("group", { name });
const nth = (cells: HTMLElement[], i: number): HTMLElement => {
  const cell = cells[i];
  if (cell === undefined) throw new Error(`the row has no cell ${String(i)}`);
  return cell;
};
const row = (grid: HTMLElement, name: RegExp) => within(grid).getByRole("row", { name });

afterEach(() => {
  vi.restoreAllMocks();
});

describe("counts beside the rates (N-2)", () => {
  it("gives every rate of the round its count", async () => {
    renderRoute("/attacks" + RUN);
    const strip = await readings();
    expect(strip).toHaveTextContent("87.5%7 of 8 attackers");
    expect(strip).toHaveTextContent("0.0%0 of 12 honest clients");
    expect(strip).toHaveTextContent("Attackers this round8of 20 clients");
    const grid = await matrix();
    expect(row(grid, /Attackers caught/)).toHaveTextContent("7 of 8");
    expect(row(grid, /Honest flagged/)).toHaveTextContent("0 of 12");
  });

  it("says why a rate is missing", async () => {
    shows(session);
    renderRoute("/attacks" + RUN);
    const strip = await readings();
    expect(strip).toHaveTextContent("Attackers caught this round—No attacker in this round");
  });
});

describe("a run in which nobody attacks", () => {
  it("does not say that the simulator made these clients attack", async () => {
    const clients = only.clients.map((c) => ({ ...c, actual: "honest", attacking: false }));
    const quiet = { ...only, clients, attackers: 0, recall: null, recall_count: null };
    shows({ ...recorded, attacks: [], first_detection_round: null, rounds: [quiet] });
    renderRoute("/attacks" + RUN);
    await matrix();
    expect(
      screen.getByText(
        "No client attacks in this run, says the simulator. The firewall never sees this.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/made these clients attack/)).not.toBeInTheDocument();
    expect(screen.queryByText(/; attackers were injected/)).not.toBeInTheDocument();
  });
});

describe("the first detection", () => {
  it("is told in words", async () => {
    renderRoute("/attacks" + RUN);
    expect(await readings()).toHaveTextContent(
      "First detectionround-000In the attack's first round",
    );
  });

  it("opens its round when another one is shown", async () => {
    shows(session, "rounds-session");
    const { router } = renderRoute("/attacks" + RUN);
    const strip = await readings();
    await userEvent.click(within(strip).getByRole("button", { name: /^First detection/ }));
    expect(router.state.location.search).toContain("round=round-001");
  });

  it("is none, with the reason, when nobody was caught", async () => {
    shows({ ...recorded, first_detection_round: null, rounds_to_detection: null });
    renderRoute("/attacks" + RUN);
    expect(await readings()).toHaveTextContent(
      "First detectionNoneNo attacker was caught in this run",
    );
  });
});

describe("the trace of every round", () => {
  const traces = (grid: HTMLElement) => within(grid).getAllByTestId("tape-round");
  const needles = (trace: HTMLElement) => within(trace).getAllByTestId("tape-needle");
  const num = (el: Element | undefined, name: string) => Number(el?.getAttribute(name));

  it("has one needle per client, as high as its score, and the threshold", async () => {
    renderRoute("/attacks" + RUN);
    const [trace, ...more] = traces(await matrix());
    if (trace === undefined) throw new Error("no trace");
    expect(more).toHaveLength(0);
    const drawn = new Map(needles(trace).map((n) => [n.dataset.client, n]));
    expect(drawn.size).toBe(only.clients.length);
    const line = num(within(trace).getByTestId("tape-threshold"), "y1");
    const limit = only.threshold?.value ?? 0;
    for (const c of only.clients) {
      const needle = drawn.get(c.client_id);
      expect(needle?.dataset.value).toBe(String(c.score));
      expect(needle?.dataset.verdict).toBe(c.verdict);
      if ((c.score ?? 0) > limit) {
        // grey up to the line, and what stands above it in the colour of its verdict
        expect(Math.abs(num(needle, "y") - line)).toBeLessThan(1);
        const above = needle?.nextElementSibling;
        expect(num(above ?? undefined, "y")).toBeLessThan(line);
        expect(above).toHaveAttribute("fill", `var(${VERDICTS[c.verdict].cssVar})`);
      } else {
        expect(num(needle, "y")).toBeGreaterThan(line - 1);
        expect(needle?.nextElementSibling?.getAttribute("fill") ?? null).toBeNull();
      }
    }
    expect(trace).toHaveAccessibleName(
      "round-000: 7 of 20 scored clients above the threshold 0.285",
    );
  });

  it("keeps a client at one place and one scale from round to round", async () => {
    wide();
    shows(session, "rounds-session");
    renderRoute("/attacks" + at("round-002"));
    const drawn = traces(await matrix());
    expect(drawn).toHaveLength(session.rounds.length);
    const x = drawn.map((t) =>
      num(
        needles(t).find((n) => n.dataset.client === "node-03"),
        "x",
      ),
    );
    expect(new Set(x).size).toBe(1);
    // the ring joins in the second round; until then its places are empty
    expect(drawn.map((t) => needles(t).length)).toEqual([8, 12, 12]);
    const lines = drawn.map((t) => num(within(t).getByTestId("tape-threshold"), "y1"));
    expect(new Set(lines).size).toBe(1);
  });

  it("draws no line when the threshold is on the whole round, and says so", async () => {
    wide();
    shows(sleeper, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const grid = await matrix();
    expect(traces(grid)).toHaveLength(20);
    expect(within(grid).queryByTestId("tape-threshold")).not.toBeInTheDocument();
    expect(row(grid, /^Spectral score/)).toHaveTextContent("threshold on the whole round");
  });

  it("marks the attackers under it only with the ground truth", async () => {
    renderRoute("/attacks" + RUN);
    const grid = await matrix();
    const marked = within(grid).getAllByTestId("tape-attacker");
    expect(marked.map((m) => m.dataset.client)).toEqual(
      only.clients.filter((c) => c.actual !== "honest").map((c) => c.client_id),
    );
    await userEvent.click(screen.getByRole("switch", { name: "Simulation ground truth" }));
    await waitFor(() => {
      expect(within(grid).queryByTestId("tape-attacker")).not.toBeInTheDocument();
    });
  });

  it("shows where the client under the pointer or the focus stands in every round", async () => {
    wide();
    shows(session, "rounds-session");
    renderRoute("/attacks" + at("round-002"));
    const grid = await matrix();
    const cell = within(grid).getByRole("link", { name: "Quarantined: ring-02, round-001" });
    await userEvent.hover(cell);
    const pointed = () =>
      within(grid)
        .queryAllByTestId("tape-cursor")
        .map((n) => n.dataset.client);
    expect(pointed()).toEqual(["ring-02", "ring-02"]);
    const score = roundOf(session, 1).clients.find((c) => c.client_id === "ring-02")?.score;
    expect(within(grid).getByTestId("tape-readout")).toHaveTextContent(
      `ring-02${formatScore(score)}`,
    );
    await userEvent.unhover(cell);
    expect(pointed()).toEqual([]);
    within(grid).getByRole("link", { name: "Allowed: node-04, round-000" }).focus();
    await waitFor(() => {
      expect(pointed()).toEqual(["node-04", "node-04", "node-04"]);
    });
  });
});

describe("the matrix at different numbers of rounds", () => {
  const icons = (grid: HTMLElement, name: string) => within(grid).queryAllByText(name);

  it("shows every score on a ruler for a few rounds", async () => {
    wide();
    shows(session, "rounds-session");
    renderRoute("/attacks" + at("round-002"));
    const grid = await matrix();
    const ring = roundOf(session, 1).clients.find((c) => c.client_id === "ring-01");
    const cells = within(row(grid, /^ring-01/)).getAllByRole("cell");
    expect(cells).toHaveLength(3);
    expect(cells[1]).toHaveTextContent(`Quarantined${formatScore(ring?.score)}`);
    expect(within(grid).queryByRole("columnheader", { name: /^Scores of/ })).toBeNull();
  });

  it("shows 20 rounds side by side: icons with their words for a screen reader and in a key", async () => {
    wide();
    shows(sleeper, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const grid = await matrix();
    expect(within(grid).getAllByRole("columnheader", { name: /^round-/ })).toHaveLength(20);
    expect(within(grid).getAllByRole("link")).toHaveLength(400);
    expect(
      within(grid).getByRole("link", { name: "Quarantined: node-04, round-011" }),
    ).toBeInTheDocument();
    expect(icons(grid, "Quarantined").every((n) => n.className.includes("sr-only"))).toBe(true);
    const key = screen.getByRole("list", { name: "Marks" });
    expect(key).toHaveTextContent("Allowed");
    expect(key).toHaveTextContent("Quarantined");
    expect(key).not.toHaveTextContent("Blocked"); // none in this run
    // the numbers of the shown round stand beside it
    const last = within(grid).getByRole("columnheader", { name: "Scores of round-011" });
    expect(last).toBeInTheDocument();
    const caught = within(row(grid, /Attackers caught/)).getAllByRole("cell");
    expect(caught).toHaveLength(21);
    expect(caught.at(-1)).toHaveTextContent("8 of 8100.0%");
  });

  it("keeps a score beside the verdict's link: a link's name holds all of its text", async () => {
    renderRoute("/attacks" + RUN);
    const link = within(await matrix()).getByRole("link", {
      name: "Quarantined: client-04, round-000",
    });
    expect(link).toHaveTextContent(/^Quarantined$/);
    expect(link.closest("td")).toHaveTextContent("0.401");
  });

  it("says the score of a verdict that is only an icon in the link's description", async () => {
    wide();
    shows(sleeper, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const cell = roundOf(sleeper, 6).clients.find((c) => c.client_id === "node-15");
    expect(
      within(await matrix()).getByRole("link", { name: "Quarantined: node-15, round-006" }),
    ).toHaveAccessibleDescription(`Spectral score ${formatScore(cell?.score)}`);
  });

  it("does not cut the names of the rates on a phone", async () => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(356);
    shows(sleeper, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const name = within(row(await matrix(), /Attackers caught/)).getByRole("rowheader");
    expect(name).toHaveTextContent(/^Attackers caught$/);
    expect(name).toHaveAttribute("title", "recall");
  });

  it("tells a rate of zero from a rate nobody measured, in the narrowest column", async () => {
    wide();
    const last = roundOf(sleeper, 19);
    const unmeasured = { ...last, recall: null, recall_count: null };
    shows({ ...sleeper, rounds: [...sleeper.rounds.slice(0, 19), unmeasured] }, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const caught = within(row(await matrix(), /Attackers caught/)).getAllByRole("cell");
    expect(within(nth(caught, 0)).getByText("0")).toBeInTheDocument();
    expect(within(nth(caught, 0)).getByText("0.0%")).toHaveClass("sr-only");
    expect(caught[19]).toHaveTextContent("—");
    expect(within(nth(caught, 19)).getByTitle(/Not measured/)).toBeInTheDocument();
  });

  it("says in which rounds a sleeper attacks", async () => {
    wide();
    shows(sleeper, "rounds-sleeper");
    renderRoute("/attacks" + at("round-011"));
    const grid = await matrix();
    const attacking = within(row(grid, /^Attacking/)).getAllByRole("cell");
    expect(attacking.slice(0, 4).map((c) => c.textContent)).toEqual(["0", "0", "8", "8"]);
    expect(
      within(grid).getByRole("link", { name: "Allowed asleep: node-04, round-001" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Marks" })).toHaveTextContent("Not attacking yet");
  });

  it("does not repeat a number of attackers that never changes", async () => {
    renderRoute("/attacks" + RUN);
    expect(within(await matrix()).queryByRole("row", { name: /^Attacking/ })).toBeNull();
  });
});

describe("a run no firewall judged", () => {
  it("still shows what the attack did to the model, round by round", async () => {
    shows(unscreened, "rounds-unscreened", "lineage-unscreened");
    renderRoute("/attacks" + at("round-002"));
    const grid = await matrix();
    for (const rate of ["12.6%", "75.0%", "99.8%"])
      expect(row(grid, /Attack success/)).toHaveTextContent(rate);
    expect(row(grid, /Clean accuracy/)).toHaveTextContent("89.2%");
    expect(within(grid).queryByRole("columnheader", { name: "Client" })).not.toBeInTheDocument();
    expect(screen.getByText("results.json")).toBeInTheDocument();
    expect(screen.queryByText("audit.jsonl")).not.toBeInTheDocument();
    const strip = await readings();
    expect(strip).toHaveTextContent("AttackBackdoor");
    expect(strip).toHaveTextContent("Attackers this round4of 10 clients");
    // The headline says why these are missing; the tiles do not say it again.
    expect(strip).toHaveTextContent(
      "Attackers caught this round—Honest clients flagged—First detection—",
    );
    expect(screen.getByText(/No firewall judged this run, so/)).toBeInTheDocument();
    expect(screen.queryByText(/has no ground truth/)).not.toBeInTheDocument();
    expect(screen.queryByText(/No client was flagged/)).not.toBeInTheDocument();
  });
});

describe("without the ground truth, as with real nodes", () => {
  const hidden: RunAttacks = {
    ...recorded,
    truth: "none",
    definition: null,
    attacks: [],
    first_detection_round: null,
    rounds_to_detection: null,
    rounds: [
      {
        ...only,
        attackers: null,
        recall: null,
        honest_fpr: null,
        recall_count: null,
        honest_fpr_count: null,
        clients: only.clients.map((c) => ({ ...c, actual: null, attacking: null })),
      },
    ],
  };

  it("answers with what the firewall saw", async () => {
    shows(hidden);
    renderRoute("/attacks" + RUN);
    const strip = await readings("What the firewall saw");
    expect(strip).toHaveTextContent("Clients this round20");
    expect(strip).toHaveTextContent("Flagged this round7of 20 clients");
    expect(strip).toHaveTextContent("Highest score0.401client-04, 0.116 above the threshold");
    expect(strip).toHaveTextContent("First flagged roundround-0007 clients");
  });

  it("shows the same when the switch hides the ground truth", async () => {
    renderRoute("/attacks" + RUN);
    await matrix();
    await userEvent.click(screen.getByRole("switch", { name: "Simulation ground truth" }));
    expect(await readings("What the firewall saw")).toHaveTextContent("Flagged this round7");
    expect(screen.queryByRole("group", { name: "Attackers and detection" })).toBeNull();
  });
});

describe("the stake that an attack cost (P5-10)", () => {
  const ledger = body("attacks-ledger") as RunAttacks;
  const last = `?${new URLSearchParams({ exp: ledger.experiment_id, round: "round-002" }).toString()}`;
  /** A run that the bridge has settled, with its own list of rounds. */
  const settled = () => {
    server.use(fixtureHandler("chain-status-ledger"), fixtureHandler("experiments-ledger"));
    return renderRoute("/attacks" + last);
  };
  const panel = async () => {
    const found = (await screen.findByRole("heading", { name: "Stake" })).closest("section");
    if (found === null) throw new Error("the heading stands in no panel");
    return found;
  };

  it("adds it up in the strip, and opens the round on the chain from there", async () => {
    const { router } = settled();
    const strip = await readings();
    expect(strip).toHaveTextContent("Slashed stake400DLORAfrom 4 clients");
    server.use(chainHandler());
    await userEvent.click(within(strip).getByRole("button", { name: /^Slashed stake/ }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/chain");
    });
    expect(router.state.location.search).toBe(last);
  });

  it("names each client that lost its stake, and where the stake went", async () => {
    settled();
    const table = within(await panel()).getByRole("table", {
      name: "Stake that each client lost on the chain",
    });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual(
      ["client-00", "client-02", "client-03", "client-05"].map((c) => `${c}Sybil ring100`),
    );
    expect(await panel()).toHaveTextContent(
      "200 burned, 200 shared out among the others that showed their update.",
    );
    expect(
      within(await panel()).getByRole("link", { name: "See it on the chain" }),
    ).toHaveAttribute("href", `/chain${last}`);
  });

  it("keeps the loss on screen when the ground truth is hidden, without the reason for it", async () => {
    settled();
    await matrix();
    await userEvent.click(screen.getByRole("switch", { name: "Simulation ground truth" }));
    const table = within(await panel()).getByRole("table");
    expect(table).toHaveTextContent("client-00100");
    expect(table).not.toHaveTextContent("Sybil ring");
    expect(await readings("What the firewall saw")).toHaveTextContent("Slashed stake400");
  });

  it("says of any other run that nobody could lose a stake, and shows no empty tile", async () => {
    renderRoute("/attacks" + RUN);
    expect(
      await screen.findByText(
        "This run is not settled on a chain, so no attacker could lose any stake.",
      ),
    ).toBeInTheDocument();
    expect(await readings()).not.toHaveTextContent("Slashed stake");
    expect(screen.queryByRole("heading", { name: "Stake" })).toBeNull();
  });
});

describe("a round Stage 1 did not judge (N-9)", () => {
  it("is announced, and its trace does not pretend to have scores", async () => {
    const detail = body("round-small") as Schemas["RoundDetail"];
    shows(small);
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round", () => HttpResponse.json(detail as never)),
    );
    renderRoute("/attacks" + RUN);
    expect(await screen.findByText("This round was only format-checked.")).toBeInTheDocument();
    const grid = await matrix();
    expect(within(grid).queryByTestId("tape-needle")).not.toBeInTheDocument();
    expect(await readings()).toHaveTextContent("Attackers caught this round0.0%0 of 1 attacker");
  });
});

describe("a run whose only round was stopped", () => {
  const stopped = body("lineage-abandoned") as Schemas["RoundLineage"];
  const url = `/attacks?exp=${stopped.experiment_id}&round=${stopped.round_id}`;

  it("says so once, and leads to its nodes: there is nothing to put into tiles or a table", async () => {
    renderRoute(url);
    expect(
      await screen.findByText(
        "This run ended before the firewall judged it, so it has no verdicts to show.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "See its nodes" })).toBeInTheDocument();
    expect(screen.getAllByText(/before the firewall judged it/)).toHaveLength(1);
    expect(screen.queryByRole("heading", { level: 2 })).not.toBeInTheDocument();
    expect(screen.queryByText("Flagged this round")).not.toBeInTheDocument();
    expect(screen.queryByText(/No firewall judged/)).not.toBeInTheDocument();
  });

  it("while its nodes still train, says that the verdicts are to come", async () => {
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round/lineage", () =>
        HttpResponse.json({ ...stopped, abandoned: false, under_way: true }),
      ),
    );
    renderRoute(url);
    expect(
      await screen.findByText(
        "The firewall has not judged this run yet, so it has no verdicts to show.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Watch its nodes" })).toBeInTheDocument();
    expect(screen.queryByText(/No firewall judged/)).not.toBeInTheDocument();
  });
});

describe("a round under way", () => {
  const running: AttackRound = {
    ...roundOf(session, 2),
    clients: [],
    threshold: null,
    score_key: null,
    recall: null,
    honest_fpr: null,
    recall_count: null,
    honest_fpr_count: null,
  };
  const open = { ...session, rounds: [roundOf(session, 0), roundOf(session, 1), running] };

  it("says so in its headline, and the tiles do not repeat it", async () => {
    shows({ ...open, truth: "none" });
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round/lineage", ({ params }) =>
        HttpResponse.json({
          ...(body("lineage-abandoned") as object),
          round_id: params.round,
          abandoned: false,
          under_way: true,
        }),
      ),
    );
    renderRoute("/attacks" + at(running.round_id));
    expect(
      await screen.findByRole("heading", {
        level: 2,
        name: "The firewall has not judged this round yet",
      }),
    ).toBeInTheDocument();
    const strip = await readings("What the firewall saw");
    expect(strip).toHaveTextContent("Flagged this round—Highest score—First flagged round");
    expect(
      screen.getByText("The firewall has not judged this round yet, so nothing was flagged."),
    ).toBeInTheDocument();
  });

  it("has no verdict, which is not the same as not taking part", async () => {
    shows(open);
    renderRoute("/attacks" + RUN);
    const cells = within(row(await matrix(), /^ring-01/)).getAllByRole("cell");
    expect(within(nth(cells, 0)).getByTitle("Did not take part")).toBeInTheDocument();
    expect(within(nth(cells, 2)).getByTitle("No verdict")).toBeInTheDocument();
  });
});
