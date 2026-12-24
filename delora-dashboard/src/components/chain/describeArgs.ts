/** The fields of an event exactly as the chain holds them, for a file. The round has its column. */
export function describeArgs(args: Record<string, unknown>): string {
  return Object.entries(args)
    .filter(([k]) => k !== "roundId")
    .map(
      ([k, v]) =>
        `${k}=${typeof v === "bigint" ? v.toString() : typeof v === "string" ? v : JSON.stringify(v)}`,
    )
    .join(", ");
}
