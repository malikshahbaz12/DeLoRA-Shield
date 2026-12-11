/**
 * ChartFrame: every chart's frame. Title, units, a source line (which endpoint and artifact) and a
 * "Table view" toggle that swaps the chart for an accessible table of the same values.
 *
 *   <ChartFrame title="Eigenvalue spectrum" units="eigenvalue" source={prov} table={<EigenTable/>}>
 *     <EigenScreeChart … />
 *   </ChartFrame>
 */
import { Table2, ChartColumn } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "../../design/primitives/Button";
import type { Provenance } from "./ProvenanceTooltip";

export interface ChartFrameProps {
  title: string;
  units?: string;
  source: Provenance;
  table: ReactNode;
  children: ReactNode;
  caption?: ReactNode;
  actions?: ReactNode;
  defaultView?: "chart" | "table";
}

export function ChartFrame({
  title,
  units,
  source,
  table,
  children,
  caption,
  actions,
  defaultView = "chart",
}: ChartFrameProps) {
  const [view, setView] = useState<"chart" | "table">(defaultView);
  return (
    <figure className="m-0">
      <div className="mb-2 flex items-start justify-between gap-3">
        <div>
          <figcaption className="text-base font-medium">{title}</figcaption>
          {units !== undefined && <p className="text-xs text-muted">{units}</p>}
        </div>
        <div className="flex items-center gap-2">
          {actions}
          <Button
            size="sm"
            variant="ghost"
            aria-pressed={view === "table"}
            onClick={() => {
              setView(view === "chart" ? "table" : "chart");
            }}
          >
            {view === "chart" ? (
              <Table2 aria-hidden className="size-3.5" />
            ) : (
              <ChartColumn aria-hidden className="size-3.5" />
            )}
            {view === "chart" ? "Table view" : "Chart view"}
          </Button>
        </div>
      </div>
      <div className="tabular">{view === "chart" ? children : table}</div>
      {caption !== undefined && <p className="mt-2 font-mono text-xs text-muted">{caption}</p>}
      <p className="mt-1 text-xs text-muted">
        Source: <span className="font-mono">{source.endpoint}</span>
        {source.artifact !== undefined && <span className="font-mono"> · {source.artifact}</span>}
      </p>
    </figure>
  );
}
