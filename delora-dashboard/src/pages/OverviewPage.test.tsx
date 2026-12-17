import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ClientRow, Schemas } from "../api/client";
import { RUN } from "../app/router.test";
import { phasesFor } from "../components/round/RoundPhaseStepper";
import { body } from "../test/fixtures";
import { renderRoute } from "../test/render";
import { topRisk } from "./OverviewPage";

const round = body("round") as Schemas["RoundDetail"];
const clients = (body("clients") as { items: ClientRow[] }).items;
const counts = round.result.verdict_counts;
type StageCap = Schemas["StageCapability"];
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
    expect(screen.getByText("Needs temporal memory").parentElement).toHaveTextContent("M4");
    expect(
      screen.getByText(`${String(Math.round(round.result.stage1_ms ?? 0))} ms`),
    ).toBeInTheDocument();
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
    // Temporal follows the engine's report in GET /api/v1/capabilities.
    expect(stage2?.available).toBe(false);
    expect(phases.temporal?.state).toBe("not-available");
    expect(phases.temporal?.note).toBe(`Arrives in ${stage2?.milestone ?? ""}`);
    expect(phases.validate?.state).toBe("done");
    expect(phases.spectral?.state).toBe("done");
    expect(phases.aggregate?.state).toBe(round.aggregate ? "done" : "pending");
  });

  it("the Temporal phase follows capabilities: loading, then built", () => {
    const loading = phasesFor(round).find((p) => p.key === "temporal");
    expect(loading?.state).toBe("not-available");
    expect(loading?.note).toBe("Checking availability");
    expect(stage2).toBeDefined();
    const built: StageCap = {
      id: "stage2",
      name: stage2?.name ?? "",
      available: true,
      milestone: null,
    };
    const temporal = phasesFor(round, built).find((p) => p.key === "temporal");
    expect(temporal?.state).toBe("pending");
  });

  it("the Temporal flag column reads the engine's milestone", async () => {
    renderRoute("/" + RUN);
    const grid = await screen.findByRole("grid");
    await waitFor(() => {
      expect(
        within(grid).getAllByTitle(`Temporal: Arrives in ${stage2?.milestone ?? ""}`).length,
      ).toBeGreaterThan(0);
    });
  });

  it("the URL round param drives the data", async () => {
    renderRoute("/?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-999");
    expect((await screen.findAllByText(/has no round 'round-999'/)).length).toBeGreaterThan(0);
  });
});
