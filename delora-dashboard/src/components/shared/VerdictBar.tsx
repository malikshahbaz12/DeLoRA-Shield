/**
 * VerdictBar: how a round divides, as one thin bar in the verdict colours with 2 px gaps. The words
 * and numbers stand in the tiles or the table beside it; the bar's own name says them again for
 * screen readers, so colour is never the only carrier.
 *
 *   <VerdictBar counts={result.verdict_counts} />
 */
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { VERDICTS, VERDICT_ORDER } from "../../lib/verdicts";

/** Exported for tests: the verdicts that occur, in the fixed order. */
export function verdictParts(counts: Readonly<Record<string, number | undefined>>) {
  return VERDICT_ORDER.flatMap((v) => {
    const n = counts[v] ?? 0;
    return n > 0 ? [{ verdict: v, n }] : [];
  });
}

/** "13 allowed, 7 quarantined"; empty when there are no verdicts. */
export function verdictWords(counts: Readonly<Record<string, number | undefined>>): string {
  return verdictParts(counts)
    .map((p) => `${formatCount(p.n)} ${VERDICTS[p.verdict].label.toLowerCase()}`)
    .join(", ");
}

export function VerdictBar({
  counts,
  className,
}: {
  counts: Readonly<Record<string, number | undefined>>;
  className?: string;
}) {
  const parts = verdictParts(counts);
  const words = verdictWords(counts);
  return (
    <div
      role="img"
      aria-label={words === "" ? "No verdicts" : words}
      className={cn("flex h-1 gap-0.5 bg-surface", className)}
    >
      {parts.map((p) => (
        <span
          key={p.verdict}
          data-verdict={p.verdict}
          style={{
            flexGrow: p.n,
            backgroundColor: `var(${p.verdict === "ALLOW" ? "--ds-border-strong" : VERDICTS[p.verdict].cssVar})`,
          }}
          className="min-w-1 basis-0"
        />
      ))}
    </div>
  );
}
