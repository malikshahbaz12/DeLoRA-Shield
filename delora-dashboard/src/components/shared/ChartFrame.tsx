/**
 * ChartFrame: every chart's frame. What it shows, its unit, a Chart | Table switch that swaps the
 * drawing for a table of the same values, one sentence that reads the chart, and the source.
 *
 * `panel` makes the frame a panel of its own, so a chart that fills a panel has one title instead
 * of two; `link` then leads to the page with the details, and `fill` gives panels that stand side
 * by side the same height.
 *
 *   <ChartFrame title="Eigenvalue spectrum" units="eigenvalue" source={prov} table={<EigenTable/>}>
 *     <EigenScreeChart … />
 *   </ChartFrame>
 */
import { useState, type ReactNode } from "react";

import { Display } from "../../design/primitives/Display";
import { Panel } from "../../design/primitives/Panel";
import { SegmentedControl } from "../../design/primitives/SegmentedControl";
import type { Provenance } from "./ProvenanceTooltip";
import { SourceLine } from "./SourceLine";

type View = "chart" | "table";

/** How a chart is framed; every chart component takes these and hands them on. */
export interface ChartPlacement {
  panel?: boolean | undefined;
  display?: { title: ReactNode; lede?: ReactNode; foot?: ReactNode } | undefined;
  link?: ReactNode;
  fill?: boolean | undefined;
}

export interface ChartFrameProps extends ChartPlacement {
  title: string;
  units?: string;
  source: Provenance;
  table: ReactNode;
  children: ReactNode;
  caption?: ReactNode;
  actions?: ReactNode;
  defaultView?: View;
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
  panel = false,
  display,
  link,
  fill = false,
}: ChartFrameProps) {
  const [view, setView] = useState<View>(defaultView);
  const controls = (
    <>
      {view === "chart" && actions}
      <SegmentedControl
        label={`View of ${title}`}
        value={view}
        onChange={setView}
        segments={[
          { value: "chart", label: "Chart", name: "Chart view" },
          { value: "table", label: "Table", name: "Table view" },
        ]}
      />
    </>
  );
  const body = (
    <>
      {view === "chart" ? children : table}
      <div className="@container mt-3">
        <div className="flex flex-col gap-x-6 gap-y-2 @xl:flex-row @xl:items-baseline">
          {caption !== undefined && <p className="min-w-0 text-sm text-ink-muted">{caption}</p>}
          <div className="flex min-w-0 items-baseline justify-between gap-4 @xl:ml-auto @xl:max-w-1/2 @xl:shrink-0">
            <SourceLine source={source} />
            {link !== undefined && <span className="shrink-0 text-sm">{link}</span>}
          </div>
        </div>
      </div>
    </>
  );
  if (display !== undefined) {
    return (
      <Display
        title={display.title}
        lede={display.lede ?? caption}
        actions={controls}
        foot={display.foot}
      >
        <figure aria-label={title} className="min-w-0">
          {view === "chart" ? children : <div className="px-6 py-4">{table}</div>}
          <div className="flex items-baseline justify-between gap-4 px-6 pb-3">
            <SourceLine source={source} />
            {link !== undefined && <span className="shrink-0 text-sm">{link}</span>}
          </div>
        </figure>
      </Display>
    );
  }
  if (panel) {
    return (
      <Panel
        title={title}
        description={units}
        actions={controls}
        className={fill ? "h-full" : undefined}
      >
        <figure aria-label={title} className="min-w-0">
          {body}
        </figure>
      </Panel>
    );
  }
  return (
    <figure className="min-w-0">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-48">
          <figcaption className="text-base font-semibold">{title}</figcaption>
          {units !== undefined && <p className="text-xs text-ink-muted">{units}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">{controls}</div>
      </div>
      {body}
    </figure>
  );
}
