/**
 * I-32 in the console, on recorded answers: the aggregator comparison (small multiples on shared
 * axes, the identical-roster check, detection-only in synthetic mode), a baseline arm's console
 * (no firewall: no verdicts, no projection, no roster edits), scenario files (export link, import
 * with a dry-run preview, re-import with the API's diff) and the report and export links.
 */
import { RUN } from "../app/router.test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { scenarioExportUrl } from "../api/queries";
import { body, fixture } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const cmp = body("studio-comparison") as Schemas["Comparison"];
const baseline = body("studio-session-baseline") as Schemas["Session"];
const created = body("studio-comparison-create") as Schemas["Comparison"];
const file = body("studio-scenario-export") as string;
const warnings = body("studio-scenario-warnings") as Schemas["Scenario"];
const built = body("studio-scenario") as Schemas["Scenario"];

describe("aggregator comparison page", () => {
  it("lists every arm on the identical roster and seed, and says synthetic is detection only", async () => {
    renderRoute(`/studio/comparisons/${cmp.id}${RUN}`);
    const table = await screen.findByRole("grid", { name: "Comparison arms" });
    for (const a of cmp.arms) expect(within(table).getByText(a.arm.label)).toBeInTheDocument();
    expect(screen.getByTestId("identical")).toHaveTextContent(
      "Identical roster and seed in every arm (checked)",
    );
    expect(screen.getByTestId("comparison-status")).toHaveTextContent("Finished");
    expect(screen.getByText(cmp.note)).toBeInTheDocument();
    expect(cmp.metrics).toEqual(["detection"]);
    expect(screen.queryByText(/Attack success rate/)).toBeNull();
    const report = within(table).getAllByRole("link", { name: "Report" })[0];
    expect(report).toHaveAttribute(
      "href",
      `${apiBaseUrl()}/api/v1/studio/sessions/${cmp.arms[0]?.session.id ?? ""}/report`,
    );
  });

  it("small multiples share one y scale per row and plot the API's per-round values", async () => {
    renderRoute(`/studio/comparisons/${cmp.id}${RUN}`);
    const fig = await screen.findByRole("figure", { name: "Malicious updates merged per round" });
    const svgs = within(fig).getAllByRole("img");
    expect(svgs).toHaveLength(cmp.arms.length);
    const tops = new Set(svgs.map((s) => s.getAttribute("data-ymax")));
    expect(tops.size).toBe(1);
    const shared = Math.max(...cmp.arms.flatMap((a) => a.rounds.map((r) => r.malicious)));
    expect([...tops][0]).toBe(String(shared));
    cmp.arms.forEach((a, i) => {
      const bars = [...(svgs[i]?.querySelectorAll("rect[data-value]") ?? [])].map((b) =>
        Number(b.getAttribute("data-value")),
      );
      expect(bars).toEqual(a.rounds.map((r) => r.malicious_merged));
    });
  });

  it("the Comparisons tab lists the recorded comparison", async () => {
    renderRoute(`/studio${RUN}&mode=comparisons`);
    const grid = await screen.findByRole("grid", { name: "Comparisons" });
    expect(within(grid).getByText(cmp.id)).toBeInTheDocument();
  });

  it("Compare aggregators in the builder starts one and opens it", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Compare aggregators" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/studio/comparisons/${created.id}`);
    });
  });
});

describe("a baseline arm's console", () => {
  it("shows unscreened tiles, no projection, a frozen roster and the arm", async () => {
    const user = userEvent.setup();
    renderRoute(`/studio/sessions/${baseline.id}${RUN}&tab=spectral`);
    const network = await screen.findByTestId("network-view");
    await waitFor(() => {
      const tiles = [...network.querySelectorAll("li[data-node]")];
      expect(tiles).toHaveLength(baseline.nodes.length);
      for (const t of tiles) expect(t.getAttribute("data-group")).toBe("unscreened");
    });
    expect(screen.queryByTestId("firewall-wall")).toBeNull();
    expect(screen.getByText(/no spectral projection/)).toBeInTheDocument();
    expect(screen.getByText(/cannot be edited/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add Sybil ring" })).toBeNull();
    expect(screen.getByRole("link", { name: "FedAvg (no firewall)" })).toHaveAttribute(
      "href",
      `/studio/comparisons/${baseline.comparison?.id ?? ""}`,
    );
    expect(screen.getByRole("link", { name: "Report" })).toHaveAttribute(
      "href",
      `${apiBaseUrl()}/api/v1/studio/sessions/${baseline.id}/report`,
    );
    await user.click(screen.getByText("Export"));
    expect(screen.getByRole("link", { name: "Verdicts JSONL" })).toHaveAttribute(
      "href",
      `${apiBaseUrl()}/api/v1/studio/sessions/${baseline.id}/export?table=verdicts&format=jsonl`,
    );
  });

  it("the API refuses roster edits to an arm (recorded 409)", () => {
    const refused = fixture("studio-arm-node-refused");
    expect(refused.status).toBe(409);
    expect((refused.body as { type: string }).type).toMatch(/comparison-arm/);
  });
});

/** Answers POST .../import with the recorded dry run or the recorded import, by the body. */
function importHandler(dry: string, apply: string) {
  return http.post(`${apiBaseUrl()}/api/v1/studio/scenarios/import`, async ({ request }) => {
    const req = (await request.json()) as { dry_run: boolean };
    const fx = fixture(req.dry_run ? dry : apply);
    return HttpResponse.json(fx.body as never, { status: fx.status });
  });
}

async function chooseFile(text: string) {
  const input = await screen.findByLabelText("Scenario file");
  fireEvent.change(input, {
    target: { files: [new File([text], "scenario.yaml", { type: "application/yaml" })] },
  });
}

describe("scenario files", () => {
  it("the export link downloads the API's YAML", async () => {
    renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    const link = await screen.findByRole("link", { name: "Export YAML" });
    expect(link).toHaveAttribute("href", scenarioExportUrl(built.id));
    expect(file).toMatch(/^# DeLoRA-Shield Studio scenario file/);
    expect(file).toContain("schema_version: 1");
  });

  it("import previews the file (dry run), then creates the scenario and opens it", async () => {
    server.use(importHandler("studio-import-dry", "studio-import"));
    const user = userEvent.setup();
    const { router } = renderRoute(`/studio${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Import scenario" }));
    await chooseFile(file);
    const diff = await screen.findByTestId("diff");
    const dry = body("studio-import-dry") as Schemas["ScenarioImportResult"];
    expect(diff).toHaveTextContent(`Nodes (${String(dry.diff.added.length)})`);
    expect(dry.scenario).toBeNull();
    const done = body("studio-import") as Schemas["ScenarioImportResult"];
    await user.click(screen.getByRole("button", { name: "Create scenario" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/studio/scenarios/${done.scenario?.id ?? ""}`);
    });
  });

  it("an invalid file shows the API's error and cannot be applied", async () => {
    server.use(importHandler("studio-import-invalid", "studio-import-invalid"));
    const user = userEvent.setup();
    renderRoute(`/studio${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Import scenario" }));
    await chooseFile("schema_version: 2\n");
    const detail = (body("studio-import-invalid") as { detail: string }).detail;
    expect(await screen.findByText(detail, { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create scenario" })).toBeDisabled();
  });

  it("a file that is too long is not sent", async () => {
    let sent = 0;
    server.use(
      http.post(`${apiBaseUrl()}/api/v1/studio/scenarios/import`, () => {
        sent += 1;
        return HttpResponse.json({});
      }),
    );
    const { file_chars } = (body("capabilities") as Schemas["Capabilities"]).studio.limits;
    const user = userEvent.setup();
    renderRoute(`/studio${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Import scenario" }));
    await chooseFile("#".repeat(file_chars + 1));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This file has 256,001 characters. A scenario file has at most 256,000.",
    );
    expect(sent).toBe(0);
    expect(screen.getByRole("button", { name: "Create scenario" })).toBeDisabled();
  });

  it("re-import shows the API's diff before changing anything", async () => {
    const user = userEvent.setup();
    renderRoute(`/studio/scenarios/${warnings.id}${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Re-import…" }));
    await chooseFile(file);
    const diff = await screen.findByTestId("diff");
    const d = (body("studio-reimport-dry") as Schemas["ScenarioImportResult"]).diff;
    for (const c of d.settings) expect(diff).toHaveTextContent(`${c.field}:`);
    expect(diff).toHaveTextContent(`Added (${String(d.added.length)})`);
    expect(diff).toHaveTextContent(`Removed (${String(d.removed.length)})`);
    expect(screen.getByRole("button", { name: "Apply changes" })).toBeEnabled();
  });
});
