/**
 * P1-10 (ADR-018): the behaviour probe panel. Every response is one the real API returned for a
 * llama-tiny federated run (runs/smoke_llama_tiny) probed by a real worker: probes-empty,
 * probe-create, probe-create-busy, probes and experiments-probe.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { fixtureHandler } from "../../test/msw/handlers";
import { server } from "../../test/msw/server";
import { renderWithClient } from "../../test/render";
import { ProbePanel } from "./ProbePanel";

const runs = (body("experiments-probe") as Schemas["ExperimentList"]).items;
const probeable = runs.find((e) => e.id === "smoke_llama_tiny");
const other = runs.find((e) => !e.probe_available);
const done = (body("probes") as Schemas["ProbeList"]).items[0];

describe("ProbePanel", () => {
  it("the recorded run list marks only the causal-LM run as probe-able", () => {
    expect(probeable?.probe_available).toBe(true);
    expect(other).toBeDefined();
  });

  it("is not shown for a run that cannot be probed", () => {
    const { container } = renderWithClient(<ProbePanel experiment={other} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows the latest probe: totals, trigger and target, and every prompt", async () => {
    renderWithClient(<ProbePanel experiment={probeable} />);
    const r = done?.result;
    expect(r).toBeTruthy();
    expect(await screen.findByText("Behaviour probe")).toBeInTheDocument();
    const table = await screen.findByRole("grid", { name: "Probe prompts and answers" });
    expect(within(table).getAllByRole("row")).toHaveLength((r?.items.length ?? 0) + 1);
    expect(screen.getByText(`${r?.trigger ?? ""} → ${r?.target_word ?? ""}`)).toBeInTheDocument();
    expect(screen.getByText(`${r?.model ?? ""} · ${r?.device ?? ""}`)).toBeInTheDocument();
    expect(within(table).getAllByText("Inserted")).toHaveLength(r?.triggered_total ?? -1);
    expect(screen.queryByText("Answered on CPU")).toBeNull(); // llama-tiny is not a GPU model
  });

  it("queues a probe and shows the API's answer when one is already in progress", async () => {
    server.use(fixtureHandler("probes-empty"));
    renderWithClient(<ProbePanel experiment={probeable} />);
    expect(await screen.findByText("No probe of this run yet.")).toBeInTheDocument();
    server.use(fixtureHandler("probe-create-busy"));
    await userEvent.click(screen.getByRole("button", { name: "Run probe" }));
    const detail = (body("probe-create-busy") as Schemas["Problem"]).detail;
    expect(await screen.findByText(detail)).toBeInTheDocument();
  });

  it("a Viewer sees the result but no Run probe button", async () => {
    server.use(fixtureHandler("auth-me-viewer"));
    renderWithClient(<ProbePanel experiment={probeable} />);
    await screen.findByRole("grid", { name: "Probe prompts and answers" });
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Run probe" })).toBeNull();
    });
  });

  it("an imported run's probe carries the Replay tag", async () => {
    const imported = { ...probeable, source: "imported" } as Schemas["ExperimentSummary"];
    renderWithClient(<ProbePanel experiment={imported} />);
    expect(await screen.findByText("Replay")).toBeInTheDocument();
  });
});
