/**
 * Aggregation methods side by side on the same held-out rounds (P2-08): one row per method, one
 * column per attacker ratio, mean with the lowest and highest seed. The firewall's row is marked by
 * its rule and weight, not by a verdict colour; no cell is ranked, since three seeds overlap.
 */
import { prov } from "../../app/provenance";
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatRate } from "../../lib/format";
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
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border text-xs text-ink-muted">
            <th scope="col" className="py-2 pr-4 text-left font-medium">
              Method
            </th>
            {ratios.map((r) => (
              <th key={r} scope="col" className="py-2 pl-4 text-right font-medium">
                {formatRate(r)} attackers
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
                  "py-2 pr-4 pl-2 text-left",
                  arm.firewall ? "font-medium" : "font-normal",
                )}
              >
                {arm.label}
              </th>
              {ratios.map((r) => {
                const cell = cells.find((c) => c.arm === arm.arm && c.ratio === r);
                const v = cell?.[metric];
                return (
                  <td key={r} className="py-2 pr-2 pl-4 text-right font-mono tabular">
                    {cell === undefined || v == null ? (
                      <span
                        className="text-ink-muted"
                        title="Does not apply: this method leaves no client out"
                      >
                        —
                      </span>
                    ) : (
                      <>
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
                          {formatRate(v.low)} – {formatRate(v.high)}
                        </span>
                      </>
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
