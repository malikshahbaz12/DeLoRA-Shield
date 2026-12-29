/**
 * Benchmarks (I-22): every gate as target beside measured value with status Pass / Missed /
 * Not measured, and the series behind them. All values come from GET /results, which reads
 * runs/<experiment>/results.json (lab runs excluded) and experiments/gates.yaml.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { CircleCheck, CircleDashed, CircleX, Gauge } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useResults } from "../api/queries";
import { prov } from "../app/provenance";
import {
  byGroup,
  CONFIDENCE,
  formatInUnit,
  formatRange,
  formatTarget,
  GATE_STATUS,
  gateCounts,
  gateNote,
  gateScope,
  namesOf,
  seriesGroups,
  type Gate,
} from "../components/benchmarks/gates";
import { ComparisonPanel } from "../components/benchmarks/ComparisonPanel";
import { GateMarks, GateScale } from "../components/benchmarks/GateScale";
import { SeriesChart } from "../components/benchmarks/SeriesChart";
import { PageHeader } from "../components/shell/PageHeader";
import { EmptyState } from "../components/shared/EmptyState";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { Display } from "../design/primitives/Display";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Tabs, TabPanel } from "../design/primitives/Tabs";
import { cn } from "../lib/cn";
import { formatCount, formatHash, plural } from "../lib/format";

const STATUS_ICON = { pass: CircleCheck, missed: CircleX, not_measured: CircleDashed } as const;
const STATUS_CLASS = {
  pass: "text-allow",
  missed: "text-block",
  not_measured: "text-ink-muted",
} as const;
const GROUP_TITLE: Record<string, string> = {
  e2_detection: "Development seeds (E-2)",
  e2_holdout: "Held-out seeds (pre-registered)",
  fedavg: "FedAvg",
  median: "Coordinate median",
  trimmed_mean: "Trimmed mean",
};

export function GateStatus({ status }: { status: Gate["status"] }) {
  const Icon = STATUS_ICON[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 align-middle text-sm font-medium",
        STATUS_CLASS[status],
      )}
    >
      <Icon aria-hidden className="size-4" />
      {GATE_STATUS[status]}
    </span>
  );
}

/** A cell of two lines: the value, and what stands behind it. */
function Lines({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return (
    <>
      <span className="block leading-5">{children}</span>
      <span className="block font-sans text-xs text-ink-muted tabular">{note}</span>
    </>
  );
}

const col = createColumnHelper<Gate>();
const columns = [
  col.accessor("name", {
    header: "Gate",
    cell: (c) => (
      <span className="block whitespace-normal sm:min-w-52">
        <Lines note={<span className="max-sm:hidden">{c.row.original.target_origin}</span>}>
          {c.getValue()}
        </Lines>
        {/* On a phone the columns at the right are off screen, and the status is the answer. */}
        <span className="block sm:hidden">
          <GateStatus status={c.row.original.status} />
        </span>
      </span>
    ),
  }),
  col.accessor((g) => g.target, {
    id: "target",
    header: "Target",
    meta: { numeric: true },
    cell: (c) => formatTarget(c.row.original),
  }),
  col.accessor("measured", {
    header: "Measured",
    meta: { numeric: true },
    cell: (c) => {
      const g = c.row.original;
      if (g.measured === null || g.source === null)
        return <span className="text-ink-muted">—</span>;
      return (
        <Lines note={gateNote(g)}>
          <ProvenanceTooltip
            source={{
              endpoint: "GET /api/v1/results",
              artifact: `${g.source.results_file}${g.source.manifest_sha256 ? `, manifest ${formatHash(g.source.manifest_sha256)}` : ""}`,
            }}
          >
            {formatInUnit(g.measured, g.unit)}
          </ProvenanceTooltip>
        </Lines>
      );
    },
  }),
  col.display({
    id: "scale",
    header: "Against the target",
    cell: (c) => {
      const { count } = c.row.original;
      return (
        <Lines
          note={
            count !== null && (
              // On its own ground, so that the line of the targets does not run through it.
              <span className="relative bg-surface pr-1">{`${CONFIDENCE} interval ${formatRange(count)}`}</span>
            )
          }
        >
          <GateScale gate={c.row.original} />
        </Lines>
      );
    },
  }),
  col.accessor("status", { header: "Status", cell: (c) => <GateStatus status={c.getValue()} /> }),
  col.accessor((g) => g.source?.experiment ?? "", {
    id: "experiment",
    header: "Run",
    meta: { mono: true },
    cell: (c) => <Lines note={gateScope(c.row.original)}>{c.getValue() || "—"}</Lines>,
  }),
];

/** How many of the targets were met. A missed one is counted, never left out. */
export function gatesAnswer(
  counts: { pass: number; missed: number; not_measured: number },
  all: number,
): string {
  return counts.pass + counts.missed === 0
    ? "No target has been measured yet"
    : `${formatCount(counts.pass)} of ${plural(all, "target")} met`;
}

export default function BenchmarksPage() {
  const results = useResults();
  const [metric, setMetric] = useState("asr");
  return (
    <>
      <PageHeader
        title="Benchmarks"
        description="Targets from the proposal, NFRs and pre-registered ADRs, beside what the runs measured."
      />
      <QueryState
        query={results}
        loadingView={
          <Panel>
            <TableSkeleton rows={14} columns={5} className="-mx-4" />
          </Panel>
        }
        empty={(d) => d.gates.length === 0 && d.series.length === 0}
        emptyView={
          <Panel>
            <EmptyState
              icon={Gauge}
              message="No results yet; run the experiments and their results appear here."
              command="make experiments"
            />
          </Panel>
        }
      >
        {(d) => {
          const counts = gateCounts(d.gates);
          const g = seriesGroups(d.series);
          const timeGate = d.gates.find((x) => x.id === "stage1_time");
          const scaling = g.stage1.filter((s) => s.source.experiment === "e5_scaling");
          const others = g.stage1.filter((s) => s.source.experiment !== "e5_scaling");
          const sizes = [...new Set(others.flatMap((s) => s.points.map((p) => p.x)))];
          return (
            <>
              <Display
                title={gatesAnswer(counts, d.gates.length)}
                lede="Every target stands on the same upright line; each ruler starts at zero and has its own unit."
                foot={
                  <StatStrip onDisplay label="Gates by status">
                    <StatTile
                      label="Pass"
                      icon={CircleCheck}
                      tone="allow"
                      value={formatCount(counts.pass)}
                      source={prov.results()}
                      footnote={`of ${plural(d.gates.length, "gate")}`}
                    />
                    <StatTile
                      label="Missed"
                      icon={CircleX}
                      tone="block"
                      value={formatCount(counts.missed)}
                      source={prov.results()}
                      footnote={namesOf(d.gates, "missed") ?? "No gate is missed"}
                    />
                    <StatTile
                      label="Not measured"
                      icon={CircleDashed}
                      value={formatCount(counts.not_measured)}
                      source={prov.results()}
                      footnote={namesOf(d.gates, "not_measured") ?? "Every gate is measured"}
                    />
                  </StatStrip>
                }
              >
                <div className="mt-4 border-t border-border [&_td:first-child]:pl-6 [&_th:first-child]:pl-6">
                  <DataTable
                    tall
                    label="Benchmark gates"
                    data={d.gates}
                    columns={columns}
                    getRowId={(x) => x.id}
                  />
                </div>
                <GateMarks />
              </Display>
              <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
                <Panel
                  className="min-w-0 xl:col-span-8"
                  title="Detection vs attacker ratio"
                  description={`Backdoor Sybil ring, alpha 0.5, policy ${d.policy_version}. The thin lines are ${CONFIDENCE} intervals.`}
                >
                  {g.detection.length === 0 ? (
                    <EmptyState icon={Gauge} message="Not measured yet." command="make e2" />
                  ) : (
                    <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
                      {byGroup(g.detection).map(([group, series]) => (
                        <SeriesChart
                          key={group}
                          title={GROUP_TITLE[group] ?? group}
                          series={series}
                          yDomain={[0, 1]}
                        />
                      ))}
                    </div>
                  )}
                </Panel>
                <div className="min-w-0 xl:col-span-4">
                  {scaling.length === 0 ? (
                    <Panel title="Stage 1 time vs clients per round">
                      <EmptyState
                        icon={Gauge}
                        message="Scaling is not measured yet; E-5 times Stage 1 for growing client counts."
                        command="make scaling"
                      />
                    </Panel>
                  ) : (
                    <SeriesChart
                      panel
                      title="Stage 1 time vs clients per round"
                      units="Slowest round per client count"
                      series={scaling}
                      others={others}
                      reference={
                        timeGate
                          ? {
                              y: timeGate.target,
                              label: `target ${formatTarget(timeGate)} (20 clients)`,
                            }
                          : undefined
                      }
                      caption={
                        others.length === 0
                          ? "The line is the slowest round per client count."
                          : `The line is the slowest round per client count. The rings are the slowest rounds of ${plural(others.length, "other experiment")}${sizes.length === 1 ? `, all with ${formatCount(sizes[0])} clients` : ""}; the gate takes the slowest of all.`
                      }
                    />
                  )}
                </div>
              </div>
              <ComparisonPanel cells={d.comparisons ?? []} />
              <Panel
                title="Standard aggregators without the firewall (V-1)"
                description="Global model after each round, by Sybil ratio. No firewall: the baseline the firewall must beat."
              >
                <Tabs
                  label="Metric"
                  value={metric}
                  onValueChange={setMetric}
                  items={[
                    { value: "asr", label: "Attack success rate" },
                    { value: "cta", label: "Clean accuracy" },
                  ]}
                >
                  {(["asr", "cta"] as const).map((m) => (
                    <TabPanel key={m} value={m}>
                      <div className="grid grid-cols-1 gap-6 pt-4 lg:grid-cols-3">
                        {byGroup(m === "asr" ? g.asr : g.cta).map(([group, series]) => (
                          <SeriesChart
                            key={group}
                            title={GROUP_TITLE[group] ?? group}
                            series={series}
                            ordinal
                            yDomain={m === "asr" ? [0, 1] : undefined}
                            height={200}
                          />
                        ))}
                      </div>
                    </TabPanel>
                  ))}
                </Tabs>
              </Panel>
            </>
          );
        }}
      </QueryState>
    </>
  );
}
