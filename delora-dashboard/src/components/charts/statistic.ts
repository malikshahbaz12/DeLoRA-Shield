/**
 * The per-client score a round's verdicts rest on, and where each client stands. Used
 * by the round trace, the score scale and the tables, so they cannot disagree.
 */
import type { ClientRow, Schemas } from "../../api/client";
import type { Verdict } from "../../lib/verdicts";

type RoundResult = Schemas["RoundResult"];

export interface StatDatum {
  client_id: string;
  verdict: Verdict;
  value: number;
}

const scoreOf = (c: ClientRow, key: string): number | null => {
  const v = (c.scores as Record<string, unknown>)[key];
  return typeof v === "number" ? v : null;
};

/**
 * Which per-client score to plot, and whether the policy compares each client by it. A policy that
 * only measures names its score too, without a threshold.
 */
export function statisticFor(
  result: RoundResult,
  clients: readonly ClientRow[],
): { key: string | null; perClient: boolean } {
  const stat = result.threshold?.statistic ?? result.measured_only;
  const has = (k: string) => clients.some((c) => scoreOf(c, k) !== null);
  if (stat != null && has(stat)) return { key: stat, perClient: true };
  for (const k of ["spectral", "combined", "peer"]) if (has(k)) return { key: k, perClient: false };
  return { key: null, perClient: false };
}

/** Why a round has no threshold, for the sentence under a figure. */
export function noThreshold(result: RoundResult): string {
  return result.measured_only == null
    ? "No threshold recorded."
    : `Policy ${result.policy_version} only measures: it sets no threshold.`;
}

/** Clients that have the score, highest first. */
export function statisticData(clients: readonly ClientRow[], key: string): StatDatum[] {
  return clients
    .flatMap((c) => {
      const value = scoreOf(c, key);
      return value === null ? [] : [{ client_id: c.client_id, verdict: c.verdict, value }];
    })
    .sort((a, b) => b.value - a.value || a.client_id.localeCompare(b.client_id));
}

export interface TraceDatum {
  client_id: string;
  verdict: Verdict;
  /** Null when the client has no score, e.g. it was rejected before Stage 1. */
  value: number | null;
}

/** Every client of the round in the order of its id, so a client keeps its place between rounds. */
export function traceData(clients: readonly ClientRow[], key: string): TraceDatum[] {
  return clients
    .map((c) => ({ client_id: c.client_id, verdict: c.verdict, value: scoreOf(c, key) }))
    .sort((a, b) => a.client_id.localeCompare(b.client_id, undefined, { numeric: true }));
}

/** The threshold that applies to each client's score, or null when the round has none. */
export function clientThreshold(result: RoundResult, clients: readonly ClientRow[]): number | null {
  return statisticFor(result, clients).perClient ? (result.threshold?.value ?? null) : null;
}

/** The score the round's verdicts rest on, for a column of rulers that share one scale. */
export interface LeadScore {
  key: string;
  threshold: number | null;
  /** The end of the ruler every row shares. */
  max: number;
}

/** Null when no single score decides a client, e.g. under decision rule v1. */
export function leadScore(
  round: { result: RoundResult; clients: readonly ClientRow[] } | undefined,
): LeadScore | null {
  if (round === undefined) return null;
  const { key, perClient } = statisticFor(round.result, round.clients);
  if (key === null || !perClient) return null;
  const threshold = clientThreshold(round.result, round.clients);
  const values = statisticData(round.clients, key).map((d) => d.value);
  return { key, threshold, max: Math.max(threshold ?? 0, ...values) };
}

export interface ThresholdFacts {
  above: number;
  scored: number;
  /** The client closest to the threshold without crossing it. */
  closest: { client_id: string; distance: number } | null;
}

/** How the round divides. The engine flags a score above the threshold, not one equal to it. */
export function thresholdFacts(data: readonly TraceDatum[], threshold: number): ThresholdFacts {
  const scored = data.flatMap((d) => (d.value === null ? [] : [{ ...d, value: d.value }]));
  const below = scored.filter((d) => d.value <= threshold).sort((a, b) => b.value - a.value);
  const nearest = below[0];
  return {
    above: scored.length - below.length,
    scored: scored.length,
    closest:
      nearest === undefined
        ? null
        : { client_id: nearest.client_id, distance: threshold - nearest.value },
  };
}
