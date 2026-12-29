/**
 * The page Model (T3.12): how a round's model was made. Every lineage here was recorded from the
 * API: a studio session of three rounds, a run that merged without a firewall, a run that only
 * judged, and a fast preview whose updates were generated.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import type { Lineage } from "../components/model/lineageText";
import { catchDownloads, parseCsv } from "../test/csv";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const EXPERIMENTS = `${apiBaseUrl()}/api/v1/experiments`;
const recorded = (name: string) => structuredClone(body(name) as Lineage);

/**
 * The page on this lineage. Its run is put into the list of runs, because some of the recorded
 * lineages come from another day than the recorded list. Every round answers with the same nodes.
 */
function show(l: Lineage) {
  const list = body("experiments") as Schemas["ExperimentList"];
  const rounds = body("rounds-session") as Schemas["RoundList"];
  const [run] = list.items;
  const [round] = rounds.items;
  if (run === undefined || round === undefined) throw new Error("nothing recorded");
  server.use(
    http.get(EXPERIMENTS, () =>
      HttpResponse.json({ ...list, items: [{ ...run, id: l.experiment_id }] }),
    ),
    http.get(`${EXPERIMENTS}/${l.experiment_id}/rounds`, () =>
      HttpResponse.json({
        ...rounds,
        items: l.steps.map((s) => ({ ...round, round_id: s.round_id })),
      }),
    ),
    http.get(`${EXPERIMENTS}/${l.experiment_id}/rounds/:round/lineage`, ({ params }) =>
      HttpResponse.json({ ...l, round_id: params.round }),
    ),
  );
  return renderRoute(`/model?exp=${l.experiment_id}&round=${l.round_id}`);
}

const says = (title: string) => screen.findByRole("heading", { name: title });
const table = () => screen.findByRole("grid", { name: "Nodes of this round" });
/** The figure's node, under the name a screen reader says. */
const strand = (name: string) =>
  within(screen.getByTestId("merge-figure")).getByRole("button", { name });
const versions = () => within(screen.getByRole("list", { name: "Model versions" }));

describe("a round that made a model", () => {
  const l = recorded("lineage-studio");
  const out = l.nodes.filter((n) => n.merged === false).map((n) => n.client_id);

  it("says the same of every node in the headline, the figure and the table", async () => {
    show(l);
    await says("8 of 12 updates went into the new model");
    const rows = within(await table())
      .getAllByRole("row")
      .slice(1)
      .map((r) => [...r.querySelectorAll("td")].map((c) => c.textContent));
    expect(rows).toHaveLength(l.nodes.length);
    expect(rows.filter((r) => r.includes("Left out")).map((r) => r[0])).toEqual(out);
    expect(rows.filter((r) => r.includes("Yes"))).toHaveLength(8);
    for (const id of out) expect(strand(`${id}: quarantined, left out`)).toBeInTheDocument();
    expect(strand("node-01: allowed, in the new model")).toBeInTheDocument();
  });

  it("leads from a node to its scores, by mouse and by keyboard", async () => {
    const { router } = show(l);
    await says("8 of 12 updates went into the new model");
    const first = strand("node-01: allowed, in the new model");
    fireEvent.keyDown(first, { key: "End" });
    const last = l.nodes.at(-1)?.client_id ?? "";
    expect(document.activeElement?.getAttribute("aria-label")).toMatch(new RegExp(`^${last}: `));
    fireEvent.keyDown(document.activeElement ?? first, { key: "Enter" });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/clients");
    });
    expect(Object.fromEntries(new URLSearchParams(router.state.location.search))).toEqual({
      exp: l.experiment_id,
      round: l.round_id,
      client: last,
    });
  });

  it("shows the model after each round, and goes to the round that is chosen", async () => {
    const { router } = show(l);
    await says("8 of 12 updates went into the new model");
    const pressed = () =>
      versions()
        .getAllByRole("button")
        .map((b) => b.getAttribute("aria-pressed"));
    expect(versions().getByText("Start")).toBeInTheDocument();
    expect(pressed()).toEqual(["false", "false", "true"]);
    await userEvent.click(versions().getByRole("button", { name: /round-000/ }));
    await waitFor(() => {
      expect(pressed()).toEqual(["true", "false", "false"]);
    });
    expect(new URLSearchParams(router.state.location.search).get("round")).toBe("round-000");
  });

  it("names the open-source model and the data by their commits", async () => {
    show(l);
    await says("8 of 12 updates went into the new model");
    for (const [name, value] of [
      ["Model", "distilbert-base-uncased"],
      ["Trained on", "fancyzhx/ag_news"],
      ["LoRA adapter", "rank 8, alpha 16"],
    ] as const)
      expect(screen.getByText(name, { selector: "dt" }).nextElementSibling).toHaveTextContent(
        value,
      );
    expect(l.model?.revision).toMatch(/^[0-9a-f]{40}$/);
    expect(screen.getByTitle(new RegExp(l.model?.revision ?? "-"))).toBeInTheDocument();
  });

  it("exports the nodes with every reason", async () => {
    const files = catchDownloads();
    show(l);
    await table();
    await userEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => {
      expect(files).toHaveLength(1);
    });
    expect(files[0]?.name).toBe(`model-${l.experiment_id}-${l.round_id}.csv`);
    const [header, ...rows] = parseCsv((await files[0]?.blob.text()) ?? "");
    const at = (name: string) => header?.indexOf(name) ?? -1;
    expect(rows.map((r) => r[at("Node")])).toEqual(l.nodes.map((n) => n.client_id));
    expect(rows.map((r) => r[at("Reason")])).toEqual(l.nodes.map((n) => n.reasons.join("; ")));
  });
});

describe("whether the files are what the run made", () => {
  const [head, broken] = ["8 of 12 updates went into the new model", "round-001"];
  const step = (change: (s: Lineage["steps"][number]) => object) => {
    const l = recorded("lineage-studio");
    return {
      ...l,
      steps: l.steps.map((s) => (s.round_id === broken ? { ...s, ...change(s) } : s)),
    };
  };

  it("confirms that each round continued the one before", async () => {
    show(recorded("lineage-studio"));
    await says(head);
    expect(
      screen.getByText(/^Every round started from exactly the model the round before it made\./),
    ).toBeInTheDocument();
  });

  it("warns of a file that was changed after it was saved, and names the round", async () => {
    show(step((s) => ({ made: s.made === null ? null : { ...s.made, intact: false } })));
    await says(head);
    expect(screen.getByText("A model file was changed after it was saved.")).toBeInTheDocument();
    expect(
      screen.getByText("The numbers in round-001 do not match the hash written into the file."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/^Every round started from exactly/)).not.toBeInTheDocument();
  });

  it("warns when a round started from another model", async () => {
    show(step(() => ({ continues: false })));
    await says(head);
    expect(screen.getByText("The rounds do not form one line.")).toBeInTheDocument();
  });
});

describe("a round that is another kind", () => {
  it("does not speak of a firewall where none ran", async () => {
    const l = recorded("lineage-unscreened");
    show(l);
    await says("All 10 updates were merged without a firewall");
    expect(within(screen.getByTestId("merge-figure")).queryByText("Firewall")).toBeNull();
    expect(within(await table()).getAllByText("Not judged")).toHaveLength(l.nodes.length);
  });

  it("makes no new model when the round was only judged", async () => {
    const l = recorded("lineage");
    show(l);
    await says("This round made no new model");
    expect(
      within(screen.getByTestId("merge-figure")).getByText("No new model"),
    ).toBeInTheDocument();
    expect(within(await table()).getAllByText("Nothing merged")).toHaveLength(l.nodes.length);
  });

  it("makes no new model when too few updates were let through", async () => {
    show(recorded("lineage-nothing-merged"));
    await says("This round made no new model");
    expect(
      screen.getByText(
        "The firewall judged 10 updates and merged none of them: a robust merge needs 3 allowed updates.",
      ),
    ).toBeInTheDocument();
    const figure = within(screen.getByTestId("merge-figure"));
    expect(figure.getByText("No new model")).toBeInTheDocument();
    expect(
      figure.getByRole("button", { name: "n-66: allowed, nothing was merged" }),
    ).toBeInTheDocument();
    expect(versions().getAllByText("no new model")).toHaveLength(2);
    expect(within(await table()).getAllByText("Nothing merged")).toHaveLength(10);
    expect(screen.queryByText(/not saved/)).not.toBeInTheDocument();
  });

  it("says that nothing was trained when the updates were generated", async () => {
    const l = recorded("lineage-quick");
    show(l);
    await says("6 of 10 updates went into the new model");
    expect(
      screen.getByText(/The updates were generated; no model was trained\./),
    ).toBeInTheDocument();
    expect(screen.getByText("None was trained")).toBeInTheDocument();
    expect(screen.getByText(l.generator ?? "-")).toBeInTheDocument();
  });

  it("does not claim to know the data of a live node", async () => {
    show({ ...recorded("lineage-studio"), live: true, dataset: null });
    await says("8 of 12 updates went into the new model");
    expect(screen.getByText("Each node's own data, unknown to this server")).toBeInTheDocument();
  });

  it("speaks of a stopped round in the past, and never calls it judged", async () => {
    const l = recorded("lineage-abandoned");
    show(l);
    await says("This round ended before the firewall judged it");
    expect(screen.getByText("9 of 20 nodes had trained.")).toBeInTheDocument();
    const figure = within(screen.getByTestId("merge-figure"));
    expect(figure.getAllByTestId("missing-node")).toHaveLength(11);
    expect(figure.getByText("Firewall, not reached")).toBeInTheDocument();
    expect(figure.getByText("No new model")).toBeInTheDocument();
    expect(versions().getByText("no verdicts")).toBeInTheDocument();
    expect(screen.queryByText(/judged only|The firewall judged/)).not.toBeInTheDocument();
  });

  it("says of a stopped round without a node that nobody had trained", async () => {
    show({ ...recorded("lineage-abandoned"), nodes: [], expected: null });
    expect(
      await screen.findByText(
        "This round ended before the firewall judged it. No node had trained.",
      ),
    ).toBeInTheDocument();
  });

  it("sends a reader from an open live round without updates to its nodes", async () => {
    const l = recorded("lineage-under-way");
    show(l);
    expect(
      await screen.findByText(
        "This round is under way. 0 of 25 nodes have sent an update. The firewall judges the updates when the round is closed.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Watch its nodes" })).toHaveAttribute(
      "href",
      `/live?live=${l.experiment_id.replace("live--", "")}`,
    );
    expect(screen.getAllByText(/0 of 25/)).toHaveLength(1);
  });

  it("does not lead to itself while the first node of a session trains", async () => {
    const l = { ...recorded("lineage-abandoned"), nodes: [], abandoned: false, under_way: true };
    show(l);
    expect(
      await screen.findByText(/^This round is under way\. 0 of 20 nodes have trained\./),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Watch its nodes" })).not.toBeInTheDocument();
  });

  it("speaks of another round that is under way, and not twice of the one on screen", async () => {
    const { steps, ...l } = recorded("lineage-under-way");
    const before = steps[0]?.round_id ?? "";
    show({ ...l, steps });
    const rounds = body("rounds-session") as Schemas["RoundList"];
    const [round] = rounds.items;
    if (round === undefined) throw new Error("nothing recorded");
    server.use(
      http.get(`${EXPERIMENTS}/${l.experiment_id}/rounds`, () =>
        HttpResponse.json({
          ...rounds,
          items: steps.map((s) => ({
            ...round,
            round_id: s.round_id,
            result_available: s.round_id !== l.round_id,
          })),
        }),
      ),
    );
    const banner = () => screen.queryByText(`${l.round_id} is under way.`);
    await screen.findByText(/^This round is under way/);
    expect(banner()).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Previous round" }));
    expect(before).not.toBe("");
    await waitFor(() => {
      expect(banner()).toBeInTheDocument();
    });
  });

  it("keeps a place for the nodes that are still training", async () => {
    const l = recorded("lineage-studio");
    const nodes = l.nodes.slice(0, 5).map((n) => ({ ...n, verdict: null, merged: null }));
    show({ ...l, under_way: true, expected: 12, nodes });
    await says("5 of 12 nodes have trained");
    const figure = within(screen.getByTestId("merge-figure"));
    expect(figure.getAllByTestId("missing-node")).toHaveLength(7);
    expect(figure.getByText("Firewall, waiting")).toBeInTheDocument();
    expect(figure.getByText("not made yet")).toBeInTheDocument();
  });
});
