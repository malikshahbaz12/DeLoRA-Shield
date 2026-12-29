import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type ClientRow, type Schemas } from "../api/client";
import { RUN } from "../app/router.test";
import { phasesFor, ranStage2 } from "../components/round/RoundPhaseStepper";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { topRisk } from "./OverviewPage";

const round = body("round") as Schemas["RoundDetail"];
const clients = (body("clients") as { items: ClientRow[] }).items;
const counts = round.result.verdict_counts;
const stage2 = (body("capabilities") as Schemas["Capabilities"]).stages.find(
  (st) => st.id === "stage2",
);

async function tile(label: string) {
  return (await screen.findByRole("button", { name: new RegExp(`^${label}`) })).textContent;
}

describe("Overview", () => {
  it("every stat equals the recorded round", async () => {
    renderRoute("/" + RUN);
    await waitFor(async () => {
      expect(await tile("Clients")).toContain(String(round.result.n_clients));
    });
    expect(await tile("Allowed")).toContain(String(counts.ALLOW));
    expect(await tile("Quarantined")).toContain(String(counts.QUARANTINE));
    expect(await tile("Rejected")).toContain(String(counts.REJECT));
    // This round was scored without Stage 2: no BLOCK, and the tile says why.
    await waitFor(async () => {
      expect(await tile("Blocked")).toContain("Stage 2 did not run");
    });
    expect(await tile("Blocked")).toContain(`Blocked${String(counts.BLOCK ?? 0)}`);
    expect(
      screen.getByText(`${String(Math.round(round.result.stage1_ms ?? 0))} ms`),
    ).toBeInTheDocument();
  });

  it("keeps the last answer on screen, marked as stale, when the API goes away", async () => {
    const { client } = renderRoute("/" + RUN);
    await waitFor(async () => {
      expect(await tile("Clients")).toContain(String(round.result.n_clients));
    });
    server.use(http.get(`${apiBaseUrl()}/api/v1/*`, () => HttpResponse.error()));
    await act(() =>
      client.invalidateQueries({ predicate: (query) => query.state.data !== undefined }),
    );
    expect((await screen.findAllByText(/^Stale: loaded at .*; API unreachable$/)).length).toBe(4);
    expect(await tile("Quarantined")).toContain(String(counts.QUARANTINE));
    expect(screen.getByRole("grid", { name: "Highest-risk clients" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Round phases" })).toBeInTheDocument();
  });

  it("lists the top clients by combined score, in the recorded order", async () => {
    renderRoute("/" + RUN);
    const grid = await screen.findByRole("grid", { name: "Highest-risk clients" });
    const expected = topRisk(clients).map((c) => c.client_id);
    await waitFor(() => {
      expect(
        within(grid)
          .getAllByRole("row")
          .slice(1)
          .map((r) => r.querySelector("td")?.textContent),
      ).toEqual(expected);
    });
  });

  it("opens the client drawer from the keyboard and syncs ?client=", async () => {
    const { router } = renderRoute("/" + RUN);
    const grid = await screen.findByRole("grid", { name: "Highest-risk clients" });
    const first = topRisk(clients)[0];
    await waitFor(() => {
      expect(within(grid).getAllByRole("row")).toHaveLength(11);
    });
    within(grid).getAllByRole("row")[1]?.focus();
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByRole("dialog")).toHaveTextContent(first?.client_id ?? "");
    expect(router.state.location.search).toContain(`client=${first?.client_id ?? ""}`);
  });

  it("marks unbuilt phases with their milestone", () => {
    const phases = Object.fromEntries(phasesFor(round, stage2).map((p) => [p.key, p]));
    expect(phases.commit?.note).toBe("Arrives in M5");
    expect(phases.reveal?.note).toBe("Arrives in M5");
    expect(phases.settle?.note).toBe("Arrives in M5");
    expect(phases.validate?.state).toBe("done");
    expect(phases.spectral?.state).toBe("done");
    expect(phases.aggregate?.state).toBe(round.aggregate ? "done" : "pending");
  });

  it("does not count a merge that let nobody in as done", () => {
    const why = "nothing merged: a robust merge needs 3 allowed updates";
    const aggregate = (method: string) =>
      phasesFor(
        {
          ...round,
          aggregate: { artifact: "lab_aggregate.json", method, included: 0, excluded: 10 },
        },
        stage2,
      ).find((p) => p.key === "aggregate");
    expect(aggregate(why)).toMatchObject({
      state: "skipped",
      fact: "nothing merged",
      note: "Nothing was merged: a robust merge needs 3 allowed updates (lab_aggregate.json)",
    });
    expect(aggregate("trimmed_mean (engine aggregator)")).toMatchObject({
      state: "skipped",
      fact: "nothing merged",
      note: "Nothing was merged (lab_aggregate.json)",
    });
  });

  it("reads the chain phases from the contracts once a bridge settles rounds there", () => {
    const track = (onChain: Parameters<typeof phasesFor>[3]) =>
      Object.fromEntries(phasesFor(round, stage2, false, onChain).map((p) => [p.key, p]));
    const facts = (p: ReturnType<typeof track>) =>
      (["commit", "reveal", "settle"] as const).map((k) => [p[k]?.state, p[k]?.fact]);

    const settled = body("chain-round-slashed") as Schemas["ChainRoundDetail"];
    expect(facts(track(settled))).toEqual([
      ["done", "10 of 10"],
      ["done", "10 of 10"],
      ["done", "4 clients slashed"],
    ]);
    const reported = body("chain-round-open") as Schemas["ChainRoundDetail"];
    expect(facts(track(reported))[2]).toEqual(["active", "Reported"]);
    // the hashes are all there, and nobody has shown an update yet
    const committed = { ...reported, phase: "commit" as const, report_status: null, revealed: 0 };
    expect(facts(track(committed))).toEqual([
      ["active", "10 of 10"],
      ["pending", "—"],
      ["pending", "—"],
    ]);

    // contracts, and this run is not on them: that is not the same as "not deployed"
    for (const [state, fact] of facts(track(null)))
      expect([state, fact]).toEqual(["not-available", "not on the chain"]);
    // while the answer is on its way the track claims nothing
    for (const [state, fact] of facts(track("loading")))
      expect([state, fact]).toEqual(["pending", "—"]);
  });

  it("the Temporal phase follows capabilities and the round's evidence", () => {
    const loading = phasesFor(round).find((p) => p.key === "temporal");
    expect(loading?.state).toBe("not-available");
    expect(loading?.note).toBe("Checking availability");
    expect(stage2).toBeDefined();
    expect(stage2?.available).toBe(true);
    const temporal = (ran?: boolean) =>
      phasesFor(round, stage2, ran).find((p) => p.key === "temporal")?.state;
    expect(temporal()).toBe("pending");
    expect(temporal(ranStage2(clients))).toBe("skipped"); // recorded without Stage 2
    const [first] = clients;
    if (first === undefined) throw new Error("no recorded clients");
    expect(temporal(ranStage2([{ ...first, temporal_flag: false }]))).toBe("done");
  });

  it("the Temporal flag column says that Stage 2 did not run", async () => {
    renderRoute("/" + RUN);
    const grid = await screen.findByRole("grid");
    await waitFor(() => {
      expect(
        within(grid).getAllByTitle("Temporal: not run by this record's policy").length,
      ).toBeGreaterThan(0);
    });
  });

  it("the URL round param drives the data", async () => {
    renderRoute("/?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-999");
    expect(await screen.findByText(/has no round named “round-999”/)).toBeInTheDocument();
  });
});
