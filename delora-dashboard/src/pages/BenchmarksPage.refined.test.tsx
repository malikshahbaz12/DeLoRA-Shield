import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { rulerEnd } from "../components/benchmarks/ComparisonTable";
import { gatePlace, gateScaleMax } from "../components/benchmarks/GateScale";
import { formatRange, gateNote, gateScope } from "../components/benchmarks/gates";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

type Results = Schemas["Results"];
type Gate = Schemas["Gate"];
const results = body("results") as Results;
const gate = (id: string): Gate => {
  const found = results.gates.find((g) => g.id === id);
  if (found === undefined) throw new Error(`no gate ${id} was recorded`);
  return found;
};
const countOf = (g: Gate) => {
  if (g.count === null) throw new Error(`${g.id} has no count`);
  return g.count;
};
const gates = () => screen.findByRole("grid", { name: "Benchmark gates" });
const rowOf = (grid: HTMLElement, g: Gate): HTMLElement => {
  const row = within(grid).getByText(g.name).closest("tr");
  if (row === null) throw new Error(`${g.name} has no row`);
  return row;
};
const percent = (style: string) => Number.parseFloat(style);
const figure = (name: string) => screen.findByRole("figure", { name });

describe("a gate names its sample (N-3)", () => {
  it("says what was counted, over which rounds, and the interval", async () => {
    renderRoute("/benchmarks" + RUN);
    const grid = await gates();
    const recall = rowOf(grid, gate("e2_holdout_recall"));
    expect(recall).toHaveTextContent("66.7%8 of 12 attackers");
    expect(recall).toHaveTextContent("95% interval 39.1% to 86.2%");
    expect(recall).toHaveTextContent("e2_holdout3 rounds, 20% attackers");
    const none = rowOf(grid, gate("null_holdout_fpr"));
    expect(none).toHaveTextContent("0.0%0 of 180 honest clients");
    expect(none).toHaveTextContent("95% interval 0.0% to 2.1%");
    expect(none).toHaveTextContent("e1_null_holdout9 rounds");
  });

  it("does not invent a sample: a time names its rounds, an uncounted rate says so", () => {
    expect(gateNote(gate("stage1_time"))).toBe("slowest of 50 rounds");
    expect(gateNote(gate("baseline_fedavg_asr_40"))).toBe("499 of 500 triggered texts");
    expect(gateNote({ ...gate("baseline_fedavg_asr_40"), count: null })).toBe(
      "sample size not recorded",
    );
    expect(gateScope(gate("baseline_fedavg_asr_40"))).toBe("40% attackers");
    expect(gateNote(gate("firewall_asr_40"))).toBeNull();
    expect(gateScope(gate("firewall_asr_40"))).toBeNull();
    expect(formatRange({ low: 0.3906, high: 0.8619 })).toBe("39.1% to 86.2%");
    // An end that is nearly none or nearly all is not written as if it were.
    expect(formatRange({ low: 0.98876, high: 0.99965 })).toBe("98.9% to over 99.9%");
    expect(formatRange({ low: 0.00035, high: 0.0112 })).toBe("under 0.1% to 1.1%");
    expect(formatRange({ low: 0, high: 1 })).toBe("0.0% to 100.0%");
  });

  it("draws the interval on the gate's own scale, from the API's numbers", async () => {
    renderRoute("/benchmarks" + RUN);
    const grid = await gates();
    for (const g of results.gates) {
      const scale = within(rowOf(grid, g)).getByTestId("gate-scale");
      const line = within(scale).queryByTestId("interval");
      if (g.count === null) {
        expect(line, g.id).toBeNull();
        continue;
      }
      const max = gateScaleMax(g);
      expect(g.count.high, g.id).toBeLessThanOrEqual(max);
      // the target stands in the middle of every ruler, zero at or right of its left end
      const { at } = gatePlace(g);
      expect(at(g.target), g.id).toBe(50);
      expect(at(g.count.high), g.id).toBeGreaterThan(at(g.count.low));
      expect(percent(line?.style.left ?? "")).toBeCloseTo(at(g.count.low), 3);
      expect(percent(line?.style.width ?? "")).toBeCloseTo(at(g.count.high) - at(g.count.low), 3);
    }
    const marks = screen.getByRole("list", { name: "Marks" });
    for (const name of [/meets the target/i, /target/i, /measured/i, /95% interval/i])
      expect(within(marks).getAllByText(name).length).toBeGreaterThan(0);
  });
});

describe("the count of gates", () => {
  it("names the gate that was missed and the one nobody measured", async () => {
    renderRoute("/benchmarks" + RUN);
    const strip = await screen.findByRole("group", { name: "Gates by status" });
    expect(strip).toHaveTextContent("Pass5of 7 gates");
    expect(strip).toHaveTextContent("Missed1Held-out recall, worst attacker ratio");
    expect(strip).toHaveTextContent("Not measured1ASR at 40% Sybils with the firewall");
  });

  it("says how many more there are, and says none plainly", async () => {
    const missed = results.gates.map((g) => ({ ...g, status: "missed" as const }));
    server.use(
      http.get("*/api/v1/results", () => HttpResponse.json({ ...results, gates: missed })),
    );
    renderRoute("/benchmarks" + RUN);
    const strip = await screen.findByRole("group", { name: "Gates by status" });
    expect(strip).toHaveTextContent("Missed7Stage 1 time, 20-client round and 6 more");
    expect(strip).toHaveTextContent("Not measured0Every gate is measured");
  });
});

describe("the lines of the detection charts", () => {
  it("carry the interval of every point", async () => {
    renderRoute("/benchmarks" + RUN);
    const chart = await screen.findByRole("group", { name: /^Held-out seeds/ });
    const drawn = within(chart).getAllByTestId("interval");
    const series = results.series.filter((s) => s.group === "e2_holdout" && s.y_unit === "ratio");
    expect(drawn).toHaveLength(series.reduce((n, s) => n + s.points.length, 0));
    const recall = series.find((s) => s.id === "e2_holdout:recall");
    const count = recall?.points[0]?.count;
    const mark = drawn.find((d) => d.dataset.series === "e2_holdout:recall");
    expect(mark?.dataset.low).toBe(String(count?.low));
    expect(mark?.dataset.high).toBe(String(count?.high));
    // the line stands at the height of its numbers: 0% on the floor, 100% at the top
    const [high, low] = [
      mark?.querySelector("line")?.getAttribute("y1"),
      mark?.querySelector("line")?.getAttribute("y2"),
    ];
    const height = (y: string | null | undefined) => (204 - Number(y)) / (204 - 16);
    expect(height(high)).toBeCloseTo(count?.high ?? 0, 2);
    expect(height(low)).toBeCloseTo(count?.low ?? 0, 2);
  });

  it("have the same numbers in the table, with the count", async () => {
    renderRoute("/benchmarks" + RUN);
    await screen.findByRole("group", { name: /^Held-out seeds/ });
    const view = screen.getByRole("group", {
      name: "View of Held-out seeds (pre-registered)",
    });
    await userEvent.click(within(view).getByRole("button", { name: "Table view" }));
    const table = await screen.findByRole("table", { name: "Held-out seeds (pre-registered)" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(9);
    expect(rows[1]).toHaveTextContent("20%Recall66.7%8 of 1239.1% to 86.2%");
  });

  it("are named at their ends, so no chart of the page needs a legend", async () => {
    renderRoute("/benchmarks" + RUN);
    await gates();
    expect(await screen.findAllByTestId("series-chart")).toHaveLength(6);
    expect(screen.queryByRole("list", { name: /legend$/ })).not.toBeInTheDocument();
  });

  it("name the policy by its version, not by a file", async () => {
    renderRoute("/benchmarks" + RUN);
    await gates();
    expect(
      screen.getByText(/^Backdoor Sybil ring, alpha 0\.5, policy 0\.3\.0\./),
    ).toBeInTheDocument();
    expect(screen.queryByText(/gates\.yaml/)).not.toBeInTheDocument();
  });
});

describe("the time of Stage 1", () => {
  const others = results.series.filter(
    (s) => s.group === "stage1_time" && s.source.experiment !== "e5_scaling",
  );

  it("shows the slowest round of every experiment, so the gate's number is in the plot", async () => {
    renderRoute("/benchmarks" + RUN);
    const chart = await figure("Stage 1 time vs clients per round");
    const dots = within(chart).getAllByTestId("other-run");
    expect(dots).toHaveLength(others.length);
    expect(within(chart).getByText("801 ms, e2_detection")).toBeInTheDocument();
    expect(chart).toHaveTextContent("7 other experiments, all with 20 clients");
    const view = screen.getByRole("group", { name: "View of Stage 1 time vs clients per round" });
    await userEvent.click(within(view).getByRole("button", { name: "Table view" }));
    const table = within(chart).getByRole("table");
    expect(within(table).getByRole("row", { name: /20 e2_detection 801 ms/ })).toBeInTheDocument();
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(5 + others.length);
  });
});

describe("the comparison of methods", () => {
  const cell = (arm: string, ratio: number) => {
    const found = results.comparisons?.find(
      (c) => c.attack === "backdoor" && c.arm === arm && c.ratio === ratio,
    );
    if (found === undefined) throw new Error(`no cell ${arm} ${String(ratio)}`);
    return found;
  };

  it("counts the attackers a method left out, with the interval", async () => {
    renderRoute("/benchmarks" + RUN);
    await userEvent.click(await screen.findByRole("tab", { name: "Attackers left out" }));
    const table = await screen.findByRole("table", { name: /^Attackers left out by method/ });
    const firewall = cell("firewall_trimmed_mean", 0.2);
    const row = within(table).getByRole("row", { name: /^DeLoRA-Shield firewall/ });
    const count = firewall.recall_count;
    if (count === null) throw new Error("the firewall's cell has no count");
    const td = within(row).getAllByRole("cell")[0];
    expect(td).toHaveTextContent(`${String(count.k)} of ${String(count.n)}`);
    expect(td).toHaveTextContent(formatRange(count));
    expect(within(row).getAllByTestId("interval")).toHaveLength(3);
    expect(screen.getByText(/the thin line is the 95% interval/)).toBeInTheDocument();
  });

  it("ends its scale at a round number past everything it draws", () => {
    expect(rulerEnd(0.22)).toBe(0.25);
    expect(rulerEnd(0.772)).toBe(0.8);
    expect(rulerEnd(0.004)).toBe(0.01);
    expect(rulerEnd(0.8)).toBe(0.8);
    expect(rulerEnd(0.93)).toBe(1);
    expect(rulerEnd(0)).toBe(0.01);
  });

  it("does not claim an interval for a rate without a count", async () => {
    renderRoute("/benchmarks" + RUN);
    const table = await screen.findByRole("table", { name: /^Attack success by method/ });
    expect(within(table).queryByTestId("interval")).not.toBeInTheDocument();
    expect(screen.queryByText(/the thin line is the 95% interval/)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/the line runs from the lowest to the highest seed/)).toBeVisible();
    });
  });
});

describe("gateScaleMax with a sample", () => {
  it("ends past the interval, so the line is never cut", () => {
    const g = gate("noniid_honest_fpr");
    expect(gateScaleMax(g)).toBeGreaterThan(countOf(g).high);
    expect(gateScaleMax(gate("e2_holdout_recall"))).toBe(1);
  });
});
