/**
 * The table view of a chart: the same values as the drawing, for reading exactly or with a screen
 * reader. A plain table (not a grid): nothing in it can be selected.
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface ChartColumn {
  key: string;
  label: ReactNode;
  numeric?: boolean;
  /** Ids and codes in the mono face; numbers are always mono. */
  mono?: boolean;
}

export function ChartTable({
  caption,
  columns,
  rows,
}: {
  caption: string;
  columns: readonly ChartColumn[];
  rows: readonly { key: string; cells: readonly ReactNode[] }[];
}) {
  return (
    <div className="relative max-h-96 scroll-pt-9 overflow-auto">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-surface">
          <tr className="border-b border-border-strong text-ink-muted">
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={cn(
                  "h-8 px-2 text-xs font-medium first:pl-0 last:pr-0",
                  c.numeric === true ? "text-right" : "text-left",
                )}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.key}
              className="border-b border-border last:border-b-0 hover:bg-surface-sunken"
            >
              {columns.map((c, i) => (
                <td
                  key={c.key}
                  className={cn(
                    "h-7 px-2 first:pl-0 last:pr-0",
                    c.numeric === true && "text-right font-mono tabular",
                    c.mono === true && "font-mono",
                  )}
                >
                  {r.cells[i]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
