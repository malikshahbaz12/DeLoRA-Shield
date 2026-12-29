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

/** A share that is a setting, not a measurement, as people say it: 0.4 -> "40%", 0.125 -> "12.5%". */
export function formatShare(value: number | null | undefined): string {
  return finite(value) ? `${Number((value * 100).toFixed(1))}%` : DASH;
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

/** "1 client", "20 clients". */
export function plural(n: number, one: string): string {
  return `${formatCount(n)} ${one}${n === 1 ? "" : "s"}`;
}

/** The count behind a rate, with what was counted: "7 of 8 attackers"; "—" without one. */
export function formatOf(count: { k: number; n: number } | null | undefined, one?: string): string {
  if (count === null || count === undefined) return DASH;
  return `${formatCount(count.k)} of ${one === undefined ? formatCount(count.n) : plural(count.n, one)}`;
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

/** The time of day of a timestamp in ms, local, to the second: "14:32:07". */
export function formatClock(ms: number): string {
  return new Date(ms).toLocaleTimeString("en-GB");
}

/**
 * Times to the second, "Dec 11, 2026, 13:01:12": the reader's own zone for display, UTC (ISO) for
 * the hover title. The console speaks English, so its times do too, in every browser. Invalid input
 * gives a dash.
 */
export function formatTime(iso: string | null | undefined): { local: string; utc: string } {
  if (typeof iso !== "string" || iso === "") return { local: DASH, utc: "" };
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return { local: iso, utc: iso };
  return {
    local: `${formatDate(iso)}, ${formatClock(date.getTime())}`,
    utc: date.toISOString().replace(".000Z", "Z"),
  };
}

/** The local date alone, for narrow columns; put formatTime(...) in the hover title. */
export function formatDate(iso: string | null | undefined): string {
  const date = new Date(iso ?? "");
  if (Number.isNaN(date.getTime())) return DASH;
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "2-digit" });
}

/** The local date and time to the minute, for lists of runs; "—" without one. */
export function formatMoment(iso: string | null | undefined): string {
  const date = new Date(iso ?? "");
  if (Number.isNaN(date.getTime())) return DASH;
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${formatDate(iso)}, ${time}`;
}

/**
 * The line of a file as people and editors count it, from 1. The API and the address (?line=) count
 * positions, from 0.
 */
export const lineNumber = (position: number): number => position + 1;

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"] as const;

/** Sizes in powers of 1024 with 1 decimal above bytes, e.g. 1536 -> "1.5 KB". */
export function formatBytes(bytes: number | null | undefined): string {
  if (!finite(bytes) || bytes < 0) return DASH;
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(value)} B` : `${value.toFixed(1)} ${BYTE_UNITS[unit]}`;
}

/** Long spans (uptime): "3 d 4 h", "5 h 12 min", "7 min", "42 s". */
export function formatSpanS(seconds: number | null | undefined): string {
  if (!finite(seconds) || seconds < 0) return DASH;
  const s = Math.floor(seconds);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d} d ${h} h`;
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min`;
  return `${s} s`;
}

/** What is left until a deadline: "0:42", "59:05", "1:02:03"; "0:00" when it has passed. */
export function formatCountdown(ms: number): string {
  const s = Math.max(0, Math.ceil(ms / 1000));
  const two = (n: number) => String(n).padStart(2, "0");
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return `${String(minutes)}:${two(s % 60)}`;
  return `${String(Math.floor(minutes / 60))}:${two(minutes % 60)}:${two(s % 60)}`;
}

/** A time that a contract keeps in seconds since 1970, as ISO for the formats above; "" if none. */
export function isoFromSeconds(seconds: bigint): string {
  const date = new Date(Number(seconds) * 1000);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString();
}

const TOKEN_DECIMALS = 18;

/** An amount of the token as the API writes it ("133.3"), in its smallest unit. */
export function tokenUnits(decimal: string): bigint {
  const [whole = "0", rest = ""] = decimal.split(".");
  return BigInt(whole + rest.padEnd(TOKEN_DECIMALS, "0"));
}

/**
 * An amount of the stake token, which a contract keeps in its smallest unit: with at most 3
 * decimals to read, and exactly. An empty symbol leaves the unit out, where a heading names it.
 */
export function formatToken(amount: bigint, symbol = "DLORA"): { text: string; exact: string } {
  const unit = symbol === "" ? "" : ` ${symbol}`;
  const one = 10n ** BigInt(TOKEN_DECIMALS);
  const digits = (rest: bigint, places: number) => {
    const text = rest.toString().padStart(places, "0").replace(/0+$/, "");
    return text === "" ? "" : `.${text}`;
  };
  const exact = `${(amount / one).toString()}${digits(amount % one, TOKEN_DECIMALS)}${unit}`;
  const thousandths = (amount * 1000n + one / 2n) / one;
  if (thousandths === 0n && amount > 0n) return { text: `under 0.001${unit}`, exact };
  const whole = (thousandths / 1000n).toLocaleString("en-US");
  return { text: `${whole}${digits(thousandths % 1000n, 3)}${unit}`, exact };
}
