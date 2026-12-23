/**
 * A calibration run is judged by a policy that only measures. Every valid update is allowed, which
 * must not read as "the firewall found nothing": each page of the round says so.
 */
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const round = body("round") as Schemas["RoundDetail"];
const attacks = body("attacks") as Schemas["RunAttacks"];
const n = round.result.n_clients;
const TITLE = "This round was only measured.";

/** The pinned round as the policy of a calibration run would have judged it. */
function measure(verdict_counts: Record<string, number> = { ALLOW: n }) {
  const result = {
    ...round.result,
    policy_version: "0.6.0",
    threshold: null,
    measured_only: "projected_peer",
    verdict_counts,
  };
  const cells = attacks.rounds.map((r) => ({
    ...r,
    threshold: null,
    clients: r.clients.map((c) => ({ ...c, verdict: "ALLOW" })),
  }));
  server.use(
    http.get("*/api/v1/experiments/:exp/rounds/:round", () =>
      HttpResponse.json({ ...round, result } as never),
    ),
    http.get("*/api/v1/runs/:exp/attacks", () =>
      HttpResponse.json({ ...attacks, rounds: cells } as never),
    ),
  );
}

describe("a round that was only measured", () => {
  it.each(["/", "/clients", "/spectral", "/attacks"])("is announced on %s", async (path) => {
    measure();
    renderRoute(path + RUN);
    const note = (await screen.findByText(TITLE)).closest("[role]");
    expect(note).toHaveTextContent("Policy 0.6.0 sets no threshold for the projected peer score");
    expect(note).toHaveTextContent("Every update that passed Stage 0 was allowed");
  });

  it("does not say that all were allowed where another rule caught one", async () => {
    measure({ ALLOW: n - 1, QUARANTINE: 1 });
    renderRoute("/" + RUN);
    const note = (await screen.findByText(TITLE)).closest("[role]");
    expect(note).not.toHaveTextContent("was allowed");
  });

  it("is not said of a round that a policy judged", async () => {
    renderRoute("/" + RUN);
    await screen.findByRole("heading", { name: "Projected peer score of every client" });
    expect(screen.queryByText(TITLE)).toBeNull();
  });

  it("shows the score it measured, and no line to stand above", async () => {
    measure();
    renderRoute("/spectral" + RUN);
    expect(
      await screen.findByRole("heading", { name: "Projected peer score of every client" }),
    ).toBeInTheDocument();
    const chart = await screen.findByTestId("statistic-chart");
    expect(within(chart).queryByTestId("threshold-line")).toBeNull();
  });

  it("has a Stage 1 rule that is never met", async () => {
    measure();
    renderRoute("/spectral" + RUN);
    const rules = await screen.findByRole("list", { name: "Rules in order" });
    expect(rules).toHaveTextContent("Projected peer score above infinity");
    expect(within(rules).getAllByText("Never met")).toHaveLength(3);
    expect(rules).not.toHaveTextContent("Quarantined");
  });

  it("tells a role that may not read policies the same from the round's record", async () => {
    measure();
    server.use(fixtureHandler("auth-me-viewer"));
    renderRoute("/spectral" + RUN);
    const said = await screen.findByText(/^The round recorded rule v2/);
    expect(said).toHaveTextContent("projected peer score measured without a threshold");
  });

  it("is not taken for a round whose threshold is on the whole round", async () => {
    measure();
    renderRoute("/attacks" + RUN);
    const grid = await screen.findByRole("grid", { name: "Verdict of each client in each round" });
    await waitFor(() => {
      expect(grid).toHaveTextContent("only measured, no threshold");
    });
    expect(grid).not.toHaveTextContent("on the whole round");
  });
});
