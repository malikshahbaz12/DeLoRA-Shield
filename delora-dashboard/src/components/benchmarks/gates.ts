/** Benchmark gate helpers (I-22): units, comparators and status words for /results gates. */
import type { Schemas } from "../../api/client";
import { formatDurationS, formatNumber, formatRate } from "../../lib/format";

export type Gate = Schemas["Gate"];
export type ResultSeries = Schemas["Series"];

const COMPARATOR: Record<Gate["comparison"], string> = { lt: "<", le: "≤", gt: ">", ge: "≥" };

export const GATE_STATUS: Record<Gate["status"], string> = {
  pass: "Pass",
  missed: "Missed",
  not_measured: "Not measured",
};

/** A value in a gate's or series' unit: ratios as %, seconds as s, counts plain. */
export function formatInUnit(value: number | null | undefined, unit: string): string {
  if (unit === "ratio") return formatRate(value);
  if (unit === "s") return formatDurationS(value);
  return formatNumber(value, 3);
}

export function formatTarget(gate: Gate): string {
  return `${COMPARATOR[gate.comparison]} ${formatInUnit(gate.target, gate.unit)}`;
}

export function gateCounts(gates: readonly Gate[]): Record<Gate["status"], number> {
  const out: Record<Gate["status"], number> = { pass: 0, missed: 0, not_measured: 0 };
  for (const g of gates) out[g.status] += 1;
  return out;
}

/** Series split for the four charts. */
export function seriesGroups(series: readonly ResultSeries[]) {
  const detection = series.filter(
    (s) => s.x_unit === "ratio" && s.y_unit === "ratio" && s.x_label === "Attacker ratio",
  );
  const asr = series.filter((s) => s.id.startsWith("m2_vulnerability:asr:"));
  const cta = series.filter((s) => s.id.startsWith("m2_vulnerability:cta:"));
  const stage1 = series.filter((s) => s.group === "stage1_time");
  return { detection, asr, cta, stage1 };
}

export function byGroup(series: readonly ResultSeries[]): [string, ResultSeries[]][] {
  const m = new Map<string, ResultSeries[]>();
  for (const s of series) {
    const g = s.group ?? s.source.experiment;
    m.set(g, [...(m.get(g) ?? []), s]);
  }
  return [...m.entries()];
}
