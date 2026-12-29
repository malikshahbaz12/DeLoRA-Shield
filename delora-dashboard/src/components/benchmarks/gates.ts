/** Benchmark gate helpers (I-22): units, comparators and status words for /results gates. */
import type { Schemas } from "../../api/client";
import {
  formatDurationS,
  formatNumber,
  formatOf,
  formatRate,
  formatShare,
  plural,
} from "../../lib/format";

export type Gate = Schemas["Gate"];
export type ResultSeries = Schemas["Series"];

/** How sure the interval of a counted rate is (`RateCount.low` and `.high`, Wilson). */
export const CONFIDENCE = "95%";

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

/** Of whom a rate is counted, so that "8 of 12" says 12 what. */
const COUNTED: Record<string, string> = {
  recall: "attacker",
  precision: "flagged client",
  honest_fpr: "honest client",
  asr: "triggered text",
};

/** One end of a range: 99.96% is not all, so it does not become "100.0%" by rounding. */
function formatEnd(rate: number): string {
  const text = formatRate(rate);
  if (rate < 1 && text === formatRate(1)) return "over 99.9%";
  return rate > 0 && text === formatRate(0) ? "under 0.1%" : text;
}

/** The two ends of a range of rates: "39.1% to 86.2%". */
export function formatRange(range: { low: number; high: number }): string {
  return `${formatEnd(range.low)} to ${formatEnd(range.high)}`;
}

/** The sample behind a measurement: "8 of 12 attackers"; null while nobody has measured it. */
export function gateNote(gate: Gate): string | null {
  if (gate.measured === null) return null;
  if (gate.count !== null) return formatOf(gate.count, COUNTED[gate.metric ?? ""]);
  if (gate.metric === "stage1_seconds")
    return gate.rounds === null ? null : `slowest of ${plural(gate.rounds, "round")}`;
  return "sample size not recorded";
}

/** The rounds a measurement was taken over: "3 rounds, 20% attackers". */
export function gateScope(gate: Gate): string | null {
  const parts = [
    // a time already names its rounds in its note
    gate.rounds !== null && gate.metric !== "stage1_seconds" ? plural(gate.rounds, "round") : null,
    gate.ratio !== null ? `${formatShare(gate.ratio)} attackers` : null,
  ].filter((part) => part !== null);
  return parts.length === 0 ? null : parts.join(", ");
}

/** The gates of one status by name: the first, and how many more there are. */
export function namesOf(gates: readonly Gate[], status: Gate["status"]): string | null {
  const names = gates.filter((g) => g.status === status).map((g) => g.name);
  const more = names.length - 1;
  return names[0] === undefined
    ? null
    : more === 0
      ? names[0]
      : `${names[0]} and ${String(more)} more`;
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
