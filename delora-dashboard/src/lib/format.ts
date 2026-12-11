/**
 * Every number, duration, percentage, hash and time format from the INTERFACE MASTER.
 * Components never call toFixed or toLocaleString directly; they use these helpers.
 */
const DASH = "—";

const finite = (value: number | null | undefined): value is number =>
  typeof value === "number" && Number.isFinite(value);

/** Scores: 3 decimals, e.g. 0.285. */
export function formatScore(value: number | null | undefined): string {
  return finite(value) ? value.toFixed(3) : DASH;
}

/** Rates (0..1) as a percentage with 1 decimal, e.g. 0.875 -> "87.5%". */
export function formatRate(value: number | null | undefined): string {
  return finite(value) ? `${(value * 100).toFixed(1)}%` : DASH;
}

/** Durations: milliseconds under 1 s ("206 ms"), else seconds with 2 decimals ("1.31 s"). */
export function formatDurationMs(ms: number | null | undefined): string {
  if (!finite(ms)) return DASH;
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`;
}

export function formatDurationS(seconds: number | null | undefined): string {
  return finite(seconds) ? formatDurationMs(seconds * 1000) : DASH;
}

/** Whole counts with thousands separators, e.g. 12000 -> "12,000". */
export function formatCount(value: number | null | undefined): string {
  return finite(value) ? Math.round(value).toLocaleString("en-US") : DASH;
}

/** A plain number with a fixed number of decimals (eigenvalues, ratios, gaps). */
export function formatNumber(value: number | null | undefined, decimals = 3): string {
  return finite(value) ? value.toFixed(decimals) : DASH;
}

/** Hashes: first 8 + "…" + last 6. Short values are returned unchanged. */
export function formatHash(hash: string | null | undefined): string {
  if (typeof hash !== "string" || hash === "") return DASH;
  return hash.length <= 16 ? hash : `${hash.slice(0, 8)}…${hash.slice(-6)}`;
}

/** Times: local time for display, UTC (ISO) for the hover title. Invalid input gives a dash. */
export function formatTime(iso: string | null | undefined): { local: string; utc: string } {
  if (typeof iso !== "string" || iso === "") return { local: DASH, utc: "" };
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return { local: iso, utc: iso };
  const local = date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  return { local, utc: date.toISOString().replace(".000Z", "Z") };
}
