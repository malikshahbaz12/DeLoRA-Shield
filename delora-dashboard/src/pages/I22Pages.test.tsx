import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { RUN } from "../test/run";
import {
  formatTarget,
  gateCounts,
  GATE_STATUS,
  seriesGroups,
} from "../components/benchmarks/gates";
import { seriesRows } from "../components/benchmarks/SeriesChart";
import { changedPaths, flattenPolicy } from "../components/policy/policyParams";
import { formatCount, formatRate } from "../lib/format";
import { body } from "../test/fixtures";
import { renderRoute } from "../test/render";
import { auditQuery } from "./AuditPage";

const results = body("results") as Schemas["Results"];
const audit = body("audit") as Schemas["AuditPage"];
const audit2 = body("audit-page2") as Schemas["AuditPage"];
const auditQ = body("audit-quarantine") as Schemas["AuditPage"];
const newest = body("audit-newest") as Schemas["AuditPage"];
const newest2 = body("audit-newest-page2") as Schemas["AuditPage"];
const p3 = body("policy-0.3.0") as Schemas["PolicyDetail"];
const p2 = body("policy-0.2.0") as Schemas["PolicyDetail"];

describe("benchmark helpers", () => {
  it("counts gate statuses and formats targets with their comparator and unit", () => {
    const c = gateCounts(results.gates);
    expect(c.pass + c.missed + c.not_measured).toBe(results.gates.length);
    const time = results.gates.find((g) => g.id === "stage1_time");
    if (time) expect(formatTarget(time)).toMatch(/^< /);
  });

  it("aligns series points by x for the chart", () => {
    const { detection } = seriesGroups(results.series);
    const rows = seriesRows(detection);
    for (const s of detection)
      for (const p of s.points) expect(rows.find((r) => r.x === p.x)?.[s.id]).toBe(p.y);
  });
});

describe("Benchmarks page", () => {
  it("shows every gate with its recorded status word", async () => {
    renderRoute("/benchmarks" + RUN);
    const grid = await screen.findByRole("grid", { name: "Benchmark gates" });
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(results.gates.length);
    });
    for (const g of results.gates) {
      const row = within(grid).getByText(g.name).closest("tr");
      expect(row).not.toBeNull();
      expect(row).toHaveTextContent(GATE_STATUS[g.status]);
      if (g.measured === null) expect(row).toHaveTextContent("—");
    }
  });
});

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

describe("Aggregator comparison (P2-08)", () => {
  const cells = results.comparisons ?? [];

  it("shows the recorded mean and range of every method, never a made-up zero", async () => {
    renderRoute("/benchmarks" + RUN);
    const table = await screen.findByRole("table", { name: /^Attack success by method/ });
    const backdoor = cells.filter((c) => c.attack === "backdoor");
    expect(backdoor.length).toBeGreaterThan(0);
    for (const c of backdoor) {
      const row = within(table).getByRole("row", { name: new RegExp(`^${escape(c.label)}`) });
      expect(row).toHaveTextContent(formatRate(c.asr?.mean));
      expect(row).toHaveTextContent(formatRate(c.asr?.high));
    }
    await userEvent.click(screen.getByRole("tab", { name: "Attackers left out" }));
    const recall = await screen.findByRole("table", { name: /^Attackers left out by method/ });
    const fedavg = within(recall).getByRole("row", { name: /^FedAvg/ });
    expect(within(fedavg).getAllByText("—")).toHaveLength(3);
  });
});

describe("Audit page", () => {
  it("maps URL filters to the API query", () => {
    const q = auditQuery(
      new URLSearchParams(
        "verdict=QUARANTINE&client_id=client-03&scope=round&cursor=50&reason_code=S1:PEER",
      ),
      "round-000",
    );
    expect(q).toEqual({
      verdict: "QUARANTINE",
      client_id: "client-03",
      round: "round-000",
      cursor: 50,
      reason_code: "S1:PEER",
    });
    expect(auditQuery(new URLSearchParams("verdict=NOPE&cursor=-1"), null)).toEqual({});
  });

  it("lists the recorded page and pages forward by cursor", async () => {
    const { router } = renderRoute("/audit" + RUN);
    const grid = await screen.findByRole("grid", { name: "Audit records" });
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").length).toBeGreaterThan(1);
    });
    expect(
      screen.getByText(
        `${String(audit.items.length)} records from line ${String(audit.cursor + 1)}`,
      ),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(router.state.location.search).toContain(`cursor=${String(audit.next_cursor)}`);
    });
    expect(
      await screen.findByText(
        `${String(audit2.items.length)} records from line ${String(audit2.cursor + 1)}`,
      ),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Previous" }));
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("cursor=");
    });
  });

  it("reads the log from its end when asked for the newest records", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/audit" + RUN);
    const grid = await screen.findByRole("grid", { name: "Audit records" });
    const top = () => within(grid).getAllByRole("row")[1];
    await waitFor(() => {
      expect(top()).toHaveTextContent(new RegExp(`^${String((audit.items[0]?.line ?? 0) + 1)}`));
    });

    await user.click(screen.getByRole("switch", { name: "Newest first" }));
    expect(router.state.location.search).toContain("order=newest");
    expect(
      await screen.findByText(`${String(newest.items.length)} newest records`),
    ).toBeInTheDocument();
    const first = newest.items[0];
    expect(
      within(screen.getByRole("grid", { name: "Audit records" })).getAllByRole("row")[1],
    ).toHaveTextContent(String((first?.line ?? 0) + 1));

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByText(
        `${String(newest2.items.length)} records before line ${formatCount(newest2.cursor + 1)}`,
      ),
    ).toBeInTheDocument();
    // An older page is history: it does not promise that new records will appear on it.
    expect(screen.queryByText(/New records appear/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(await screen.findByText(/New records appear/)).toBeInTheDocument();
  });

  it("asks the API for the newest records only when the URL says so", () => {
    expect(auditQuery(new URLSearchParams("order=newest&cursor=1230"), null)).toEqual({
      order: "desc",
      cursor: 1230,
    });
    expect(auditQuery(new URLSearchParams("order=sideways"), null)).toEqual({});
  });

  it("filters by verdict from the URL", async () => {
    renderRoute(`/audit${RUN}&verdict=QUARANTINE`);
    expect(
      await screen.findByText(
        `${String(auditQ.items.length)} records from line ${String(auditQ.cursor + 1)}`,
      ),
    ).toBeInTheDocument();
  });
});

describe("Policy page", () => {
  it("flattens a policy and finds the parameters that differ", () => {
    const a = flattenPolicy(p3.content);
    expect(a.find((p) => p.path === "stage1.tau_projected_peer")?.value).toBe(
      (p3.content.stage1 as Record<string, unknown>).tau_projected_peer,
    );
    const diff = changedPaths(a, flattenPolicy(p2.content));
    expect(diff.has("version")).toBe(true);
    expect(diff.has("stage1.decision_rule")).toBe(true);
  });

  it("opens the active policy and compares with another version", async () => {
    renderRoute(`/policy${RUN}&compare=0.2.0`);
    expect(await screen.findByText(`Policy ${p3.version}`)).toBeInTheDocument();
    const n = changedPaths(flattenPolicy(p3.content), flattenPolicy(p2.content)).size;
    expect(
      await screen.findByText(`${String(n)} parameters differ from 0.2.0; they are shown in bold.`),
    ).toBeInTheDocument();
  });
});
