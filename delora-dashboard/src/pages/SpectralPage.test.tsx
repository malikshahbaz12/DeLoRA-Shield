import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type ClientRow, type Schemas } from "../api/client";
import { RUN } from "../app/router.test";
import { statisticData, statisticFor } from "../components/spectral/ClientStatisticChart";
import { attackerIds, axisLabels, instancesByVerdict } from "../components/spectral/projection";
import { reasonSentence } from "../lib/reasons";
import { body, fixture } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const round = body("round") as Schemas["RoundDetail"];
const clients = (body("clients") as { items: ClientRow[] }).items;
const projection = body("projection") as Schemas["Projection"];
const evaluation = body("evaluation") as Schemas["RoundEvaluation"];
const URL_ = "/spectral" + RUN;

describe("Spectral helpers", () => {
  it("groups instances by engine verdict, matching the round's counts", () => {
    const groups = instancesByVerdict(projection.points);
    for (const [v, n] of Object.entries(round.result.verdict_counts)) {
      if (v === "REJECT") continue; // rejected updates never reach the matrix
      expect(groups[v as keyof typeof groups]).toHaveLength(n);
    }
  });

  it("labels axes with the recorded explained variance", () => {
    expect(axisLabels(projection)[0]).toBe(
      `PC1 (${((projection.explained_variance_ratio[0] ?? 0) * 100).toFixed(1)}%)`,
    );
  });

  it("plots the threshold's own statistic when it is per-client", () => {
    const stat = statisticFor(round.result, clients);
    expect(stat).toEqual({ key: round.result.threshold?.statistic, perClient: true });
    expect(statisticData(clients, stat.key ?? "")).toHaveLength(
      clients.filter((c) => c.stage === "stage1").length,
    );
  });
});

describe("Spectral page", () => {
  it("draws one scree bar per eigenvalue and falls back to 2D without WebGL", async () => {
    renderRoute(URL_);
    const scree = await screen.findByTestId("scree-chart");
    expect(scree.dataset.bars).toBe(String(round.result.eigenvalues?.length));
    expect(await screen.findByText(/3D view unavailable on this device/)).toBeInTheDocument();
    const scatter = await screen.findByTestId("scatter-2d");
    expect(scatter.querySelectorAll("[data-verdict]")).toHaveLength(projection.points.length);
    expect(scatter.querySelectorAll('[data-verdict="QUARANTINE"]')).toHaveLength(
      round.result.verdict_counts.QUARANTINE ?? 0,
    );
  });

  it("logs every verdict of the round, excluded clients first, and opens a client", async () => {
    renderRoute(URL_);
    const lines = within(await screen.findByRole("list", { name: "Verdict log" })).getAllByRole(
      "listitem",
    );
    expect(lines).toHaveLength(clients.length);
    const excluded = clients.filter((c) => c.verdict !== "ALLOW");
    lines.slice(0, excluded.length).forEach((line, i) => {
      expect(line).toHaveTextContent(excluded[i]?.client_id ?? "?");
      expect(line).toHaveTextContent(reasonSentence(excluded[i]?.reasons[0] ?? "?"));
    });
    const first = lines[0];
    if (first === undefined) throw new Error("empty log");
    await userEvent.click(within(first).getByRole("button"));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("selecting a point syncs ?client= and opens the drawer", async () => {
    const { router } = renderRoute(URL_);
    const id = projection.points[0]?.client_id ?? "";
    const point = await screen.findByRole("button", { name: new RegExp(`^${id},`) });
    point.focus();
    await userEvent.keyboard("{Enter}");
    expect(router.state.location.search).toContain(`client=${id}`);
    expect(await screen.findByRole("dialog")).toHaveTextContent(id);
  });

  it("ground-truth overlay is off by default, rings attackers when on, never recolours", async () => {
    const { router } = renderRoute(URL_);
    const toggle = await screen.findByRole("switch", { name: "Simulation ground truth" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    const scatter = await screen.findByTestId("scatter-2d");
    const before = [...scatter.querySelectorAll("[data-verdict]")].map((g) =>
      g.getAttribute("data-verdict"),
    );
    expect(scatter.querySelectorAll('[data-testid="truth-ring"]')).toHaveLength(0);
    await userEvent.click(toggle);
    await waitFor(() => {
      expect(scatter.querySelectorAll('[data-testid="truth-ring"]')).toHaveLength(
        attackerIds(evaluation).size,
      );
    });
    expect(
      [...scatter.querySelectorAll("[data-verdict]")].map((g) => g.getAttribute("data-verdict")),
    ).toEqual(before);
    expect(router.state.location.search).toContain("overlay=truth");
  });

  it("offers no overlay, and never asks for labels, on a run that is not simulated", async () => {
    const exps = fixture("experiments");
    const items = (exps.body as { items: Schemas["ExperimentSummary"][] }).items.map((e) => ({
      ...e,
      simulated: false,
    }));
    let evaluationRequested = false;
    server.use(
      http.get(apiBaseUrl() + exps.request.path, () =>
        HttpResponse.json({ ...(exps.body as object), items }),
      ),
      http.get(apiBaseUrl() + fixture("evaluation").request.path, () => {
        evaluationRequested = true;
        return HttpResponse.json(evaluation);
      }),
    );
    renderRoute(URL_);
    expect(
      await screen.findByText("Ground truth exists only for simulated runs."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Simulation ground truth" })).toBeNull();
    expect(evaluationRequested).toBe(false);
  });

  it("does not ask for the labels of a Studio run: they stay in the Studio (ADR-006)", async () => {
    const exps = fixture("experiments");
    const items = (exps.body as { items: Schemas["ExperimentSummary"][] }).items.map((e) => ({
      ...e,
      experiment: "studio",
    }));
    let evaluationRequested = false;
    server.use(
      http.get(apiBaseUrl() + exps.request.path, () =>
        HttpResponse.json({ ...(exps.body as object), items }),
      ),
      http.get(apiBaseUrl() + fixture("evaluation").request.path, () => {
        evaluationRequested = true;
        return HttpResponse.json(evaluation);
      }),
    );
    renderRoute(URL_);
    await screen.findByTestId("scatter-2d");
    expect(await screen.findByText(/roles you assigned/)).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Simulation ground truth" })).toBeNull();
    expect(evaluationRequested).toBe(false);
  });
});
