/**
 * Aggregation methods side by side on the same held-out rounds (P2-08): one row per method, one
 * column per attacker ratio, mean with the lowest and highest seed. Every cell draws the same three
 * numbers on one shared scale: a line from the lowest to the highest seed and a dot at the mean.
 * The firewall's row is marked by its ground and weight, not by a verdict colour; no cell is
 * ranked, since three seeds overlap.
 */
import { prov } from "../../app/provenance";
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatNumber, formatRate } from "../../lib/format";
import { axisFor } from "../charts/plot";
import { ProvenanceTooltip } from "../shared/ProvenanceTooltip";

export type ComparisonCell = Schemas["ComparisonCell"];
export type ComparisonMetric = "asr" | "honest_fpr" | "recall" | "cta";

/** Distinct attacks, ratios and methods in the order the API lists them. */
export function comparisonAxes(cells: readonly ComparisonCell[]) {
  return {
    ratios: [...new Set(cells.map((c) => c.ratio))].sort((a, b) => a - b),
    arms: [...new Map(cells.map((c) => [c.arm, c])).values()],
  };
}

/** The seeds' range and mean on a scale that ends at `max`; the numbers stand beside it. */
function RangeMark({
  low,
  mean,
  high,
  max,
  strong,
}: {
  low: number;
  mean: number;
  high: number;
  max: number;
  strong: boolean;
}) {
  const at = (v: number) => `${String(Math.min(100, Math.max(0, (v / max) * 100)))}%`;
  const ink = strong ? "bg-ink" : "bg-ink-subtle";
  return (
    <span aria-hidden data-testid="range-mark" className="relative block h-4 min-w-16 flex-1">
      <span className="absolute inset-x-0 bottom-0 border-t border-border-strong" />
      <span className="absolute inset-y-0 left-0 border-l border-border-strong" />
      <span
        className={cn("absolute top-1/2 h-0.5 -translate-y-1/2", ink)}
        style={{ left: at(low), width: `calc(${at(high)} - ${at(low)})` }}
      />
      <span
        className={cn(
          "absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full",
          ink,
        )}
        style={{ left: at(mean) }}
      />
    </span>
  );
}

export function ComparisonTable({
  cells,
  metric,
  caption,
}: {
  cells: readonly ComparisonCell[];
  metric: ComparisonMetric;
  caption: string;
}) {
  const { ratios, arms } = comparisonAxes(cells);
  const highs = cells.flatMap((c) => (c[metric] == null ? [] : [c[metric].high]));
  const axis = axisFor(highs, { include: [0], count: 4 });
  const max = Math.min(1, axis.max);
  const end = `${formatNumber(max * 100, 0)}%`;
  return (
    <div className="relative -mx-4 overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border-strong text-xs text-ink-muted">
            <th scope="col" className="w-72 py-2 pr-4 pl-4 text-left align-bottom font-medium">
              Method
            </th>
            {ratios.map((r) => (
              <th key={r} scope="col" className="py-2 pr-4 pl-4 text-left font-medium">
                {formatRate(r)} attackers
                <span aria-hidden className="mt-0.5 flex items-baseline gap-4 font-normal">
                  <span className="flex min-w-16 flex-1 justify-between">
                    <span>{formatNumber(0, 0)}%</span>
                    <span>{end}</span>
                  </span>
                  <span className="w-24" />
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {arms.map((arm) => (
            <tr
              key={arm.arm}
              className={cn(
                "border-b border-border last:border-0",
                arm.firewall && "bg-surface-sunken font-medium",
              )}
            >
              <th
                scope="row"
                className={cn(
                  "py-2 pr-4 pl-4 text-left",
                  arm.firewall ? "font-medium" : "font-normal",
                )}
              >
                {arm.label}
              </th>
              {ratios.map((r) => {
                const cell = cells.find((c) => c.arm === arm.arm && c.ratio === r);
                const v = cell?.[metric];
                return (
                  <td key={r} className="py-2 pr-4 pl-4 font-mono tabular">
                    {cell === undefined || v == null ? (
                      <span
                        className="block text-right text-ink-muted"
                        title="Does not apply: this method leaves no client out"
                      >
                        —
                      </span>
                    ) : (
                      <span className="flex items-center gap-4">
                        <RangeMark {...v} max={max} strong={arm.firewall} />
                        <span className="w-24 shrink-0 text-right">
                          <ProvenanceTooltip
                            source={{
                              ...prov.results(),
                              artifact: cell.source.results_file,
                              note: `Mean of ${String(cell.rounds)} held-out rounds, one per seed`,
                            }}
                          >
                            {formatRate(v.mean)}
                          </ProvenanceTooltip>
                          <span className="block text-xs font-normal text-ink-muted">
                            {formatRate(v.low)} to {formatRate(v.high)}
                          </span>
                        </span>
                      </span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
