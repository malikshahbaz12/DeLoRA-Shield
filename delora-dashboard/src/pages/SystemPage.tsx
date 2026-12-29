/**
 * System (I-34, Admin): what an operator checks first. Readiness checks, versions and uptime,
 * the job queue, workers with their heartbeat age, disk use of the runs folder, the API's recent
 * error log lines and recently failed or interrupted jobs. Everything comes from
 * GET /api/v1/admin/system, re-read every few seconds.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { CircleAlert, CircleCheck, CircleDashed, CircleX, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { Schemas } from "../api/client";
import { useSystemStatus } from "../api/queries";
import { Ruler } from "../components/charts/ScoreScale";
import { CopyableHash } from "../components/shared/CopyableHash";
import { EmptyState } from "../components/shared/EmptyState";
import { Fact, Facts } from "../components/shared/Facts";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { PageHeader } from "../components/shell/PageHeader";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { FactsSkeleton } from "../design/primitives/Skeleton";
import { cn } from "../lib/cn";
import {
  formatBytes,
  formatClock,
  formatCount,
  formatDurationS,
  formatSpanS,
  formatTime,
} from "../lib/format";

export const SYSTEM_API = "GET /api/v1/admin/system";
const source = { endpoint: SYSTEM_API };

type Worker = Schemas["WorkerRow"];
type RecentError = Schemas["RecentError"];
type FailedJob = Schemas["FailedJob"];

function Time({ iso }: { iso: string | null | undefined }) {
  const t = formatTime(iso);
  return <span title={t.utc}>{t.local}</span>;
}

/** Characters of a machine name that stay at each end. */
const ENDS = 14;

/** A long machine name on one line: both ends stay, because names often differ in the last part. */
function Shortened({ text }: { text: string }) {
  const long = text.length > 2 * ENDS + 1;
  return <span title={text}>{long ? `${text.slice(0, ENDS)}…${text.slice(-ENDS)}` : text}</span>;
}

/** Text of any length in the one column that gives way, so that the table fits its panel. */
const FILLS = { className: "w-full max-w-0 min-w-48" };
function Wrapped({ children }: { children: ReactNode }) {
  return <span className="block break-words whitespace-normal">{children}</span>;
}

const wcol = createColumnHelper<Worker>();
/** `staleS`: from this heartbeat age on the API counts a worker as gone. */
const workerColumns = (staleS: number) => [
  wcol.accessor("id", {
    header: "Worker",
    meta: { mono: true },
    cell: (c) => <Shortened text={c.getValue()} />,
  }),
  wcol.accessor("online", {
    header: "State",
    cell: (c) => {
      const online = c.getValue();
      const Icon = online ? CircleCheck : CircleAlert;
      return (
        <span
          className={cn(
            "inline-flex items-center gap-1.5",
            !online && "font-medium text-quarantine",
          )}
        >
          <Icon aria-hidden className={cn("size-4", online && "text-allow")} />
          {online ? "online" : "heartbeat stale"}
        </span>
      );
    },
  }),
  wcol.accessor("heartbeat_age_s", {
    header: "Heartbeat age",
    cell: (c) => (
      <span className="inline-flex items-center gap-2">
        <Ruler
          value={Math.min(c.getValue(), 2 * staleS)}
          max={2 * staleS}
          threshold={staleS}
          color={c.row.original.online ? "var(--ds-ink-muted)" : "var(--ds-quarantine)"}
          className="w-16"
        />
        <span title={`Counted as gone after ${formatDurationS(staleS)}`}>
          {formatDurationS(c.getValue())}
        </span>
      </span>
    ),
  }),
  wcol.accessor("concurrency", { header: "Concurrency", cell: (c) => formatCount(c.getValue()) }),
  wcol.accessor("hostname", {
    header: "Host",
    meta: { mono: true },
    cell: (c) => <Shortened text={c.getValue()} />,
  }),
  wcol.accessor("pid", { header: "PID", meta: { mono: true }, cell: (c) => String(c.getValue()) }),
  wcol.accessor("started_utc", { header: "Started", cell: (c) => <Time iso={c.getValue()} /> }),
];

const ecol = createColumnHelper<RecentError>();
const errorColumns = [
  ecol.accessor("ts", { header: "Time", cell: (c) => <Time iso={c.getValue()} /> }),
  ecol.accessor("logger", { header: "Logger", meta: { mono: true } }),
  ecol.accessor("message", {
    header: "Message",
    meta: FILLS,
    cell: (c) => <Wrapped>{c.getValue()}</Wrapped>,
  }),
  ecol.accessor("error_type", {
    header: "Error",
    meta: { mono: true },
    cell: (c) => c.getValue() ?? "",
  }),
  ecol.accessor("request_id", {
    header: "Request id",
    meta: { mono: true, notOnPhone: true },
    cell: (c) => {
      const id = c.getValue();
      return id === null ? "" : <CopyableHash value={id} label="request id" />;
    },
  }),
  ecol.accessor("job_id", {
    header: "Job",
    meta: { mono: true, notOnPhone: true },
    cell: (c) => c.getValue() ?? "",
  }),
];

const fcol = createColumnHelper<FailedJob>();
const failedColumns = [
  fcol.accessor("finished_utc", { header: "Ended", cell: (c) => <Time iso={c.getValue()} /> }),
  fcol.accessor("id", { header: "Job", meta: { mono: true } }),
  fcol.accessor("kind", { header: "Kind" }),
  fcol.accessor("status", { header: "Status" }),
  fcol.accessor("error", {
    header: "Reason",
    meta: FILLS,
    cell: (c) => <Wrapped>{c.getValue() ?? ""}</Wrapped>,
  }),
];

const CHECK_LABEL: Record<string, string> = {
  database: "Database",
  worker: "Worker",
  runs_dir: "Runs folder",
};
const CHECK: Record<string, { text: string; icon: LucideIcon; tone: string }> = {
  ok: { text: "OK", icon: CircleCheck, tone: "text-allow" },
  fail: { text: "Failing", icon: CircleX, tone: "text-block" },
  not_required: { text: "Not required", icon: CircleDashed, tone: "text-ink-muted" },
};

/** The key of one part of the disk bar. */
function Swatch({ className }: { className: string }) {
  return (
    <span aria-hidden className={cn("mr-2 inline-block size-2.5 align-baseline", className)} />
  );
}

/** The disk the runs are on: this project's runs, everything else, and what is free. */
function DiskBar({ disk }: { disk: NonNullable<Schemas["SystemStatus"]["disk"]> }) {
  const total = disk.filesystem_total_bytes || 1;
  const other = Math.max(0, total - disk.filesystem_free_bytes - disk.runs_bytes);
  return (
    <div
      role="img"
      aria-label={`${formatBytes(disk.runs_bytes)} of runs, ${formatBytes(disk.filesystem_free_bytes)} free of ${formatBytes(disk.filesystem_total_bytes)}`}
      className="mb-2 flex h-3 gap-px overflow-hidden rounded-[2px] bg-border"
    >
      <span className="min-w-0.5 bg-ink" style={{ flexGrow: disk.runs_bytes / total }} />
      <span className="bg-ink-subtle" style={{ flexGrow: other / total }} />
      <span
        className="bg-surface-sunken"
        style={{ flexGrow: disk.filesystem_free_bytes / total }}
      />
    </div>
  );
}

export default function SystemPage() {
  const status = useSystemStatus();
  return (
    <>
      <PageHeader
        title="System"
        description="Health of this deployment: readiness, versions, queue, workers, disk and recent errors."
      />
      <QueryState
        query={status}
        loadingView={
          <>
            <StatStrip label="Health">
              {["Readiness", "Uptime", "Jobs running", "Workers online"].map((label) => (
                <StatTile key={label} label={label} value="" loading />
              ))}
            </StatStrip>
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
              {[0, 1, 2].map((panel) => (
                <Panel key={panel}>
                  <FactsSkeleton rows={6} />
                </Panel>
              ))}
            </div>
          </>
        }
      >
        {(st) => {
          const queued = st.queue.reduce((n, r) => n + r.queued, 0);
          const running = st.queue.reduce((n, r) => n + r.running, 0);
          const online = st.workers.filter((w) => w.online).length;
          const ready = st.readiness.status === "ready";
          return (
            <>
              <StatStrip label="Health">
                <StatTile
                  label="Readiness"
                  value={ready ? "Ready" : "Not ready"}
                  icon={ready ? CircleCheck : CircleAlert}
                  tone={ready ? "allow" : "block"}
                  source={{ endpoint: "GET /api/v1/readyz" }}
                />
                <StatTile label="Uptime" value={formatSpanS(st.uptime_s)} source={source} />
                <StatTile
                  label="Jobs running"
                  value={formatCount(running)}
                  source={source}
                  footnote={queued === 0 ? "None waiting" : `${formatCount(queued)} waiting`}
                />
                <StatTile
                  label="Workers online"
                  value={formatCount(online)}
                  source={source}
                  status={
                    online === 0
                      ? { kind: "warning", text: "Quick runs and sessions wait" }
                      : undefined
                  }
                />
              </StatStrip>

              <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
                <Panel title="Readiness checks">
                  <Facts>
                    {Object.entries(st.readiness.checks).map(([name, check]) => {
                      const state = CHECK[check.status];
                      const Icon = state?.icon ?? CircleDashed;
                      return (
                        <Fact
                          key={name}
                          name={CHECK_LABEL[name] ?? name}
                          data-testid={`check-${name}`}
                        >
                          {check.detail ? (
                            <span className="mr-3 text-ink-muted">{check.detail}</span>
                          ) : null}
                          <span className="inline-flex items-center gap-1.5 align-middle font-medium">
                            <Icon aria-hidden className={cn("size-4", state?.tone)} />
                            {state?.text ?? check.status}
                          </span>
                        </Fact>
                      );
                    })}
                    <Fact name="Job queue">
                      {st.queue.length === 0
                        ? "No job is queued or running."
                        : st.queue.map((r) => (
                            <span key={r.kind} className="block">
                              <span className="font-mono">{r.kind}</span>: {formatCount(r.queued)}{" "}
                              queued, {formatCount(r.running)} running
                            </span>
                          ))}
                    </Fact>
                  </Facts>
                </Panel>
                <Panel title="Versions">
                  <Facts>
                    <Fact name="Mode" mono>
                      {st.deployment_mode}
                    </Fact>
                    <Fact name="API" mono>
                      {st.versions.api}
                    </Fact>
                    <Fact name="Engine" mono>
                      {st.versions.engine}
                    </Fact>
                    <Fact name="Python" mono>
                      {st.versions.python}
                    </Fact>
                    <Fact name="Database" mono>
                      {st.versions.database}, schema {st.versions.schema_revision ?? "none"}
                      {st.versions.schema_revision !== st.versions.schema_head &&
                        ` (code needs ${st.versions.schema_head ?? "none"})`}
                    </Fact>
                    <Fact name="Started">
                      <Time iso={st.started_utc} />
                    </Fact>
                  </Facts>
                </Panel>
                <Panel title="Disk use of the runs folder">
                  {st.disk === null ? (
                    <p className="text-sm text-ink-muted">The runs folder does not exist yet.</p>
                  ) : (
                    <>
                      <DiskBar disk={st.disk} />
                      <Facts>
                        <Fact
                          name={
                            <>
                              <Swatch className="bg-ink" />
                              Runs
                            </>
                          }
                          data-testid="runs-bytes"
                        >
                          {formatBytes(st.disk.runs_bytes)} in {formatCount(st.disk.runs_files)}{" "}
                          files
                        </Fact>
                        <Fact
                          name={
                            <>
                              <Swatch className="bg-ink-subtle" />
                              Other files
                            </>
                          }
                        >
                          {formatBytes(
                            Math.max(
                              0,
                              st.disk.filesystem_total_bytes -
                                st.disk.filesystem_free_bytes -
                                st.disk.runs_bytes,
                            ),
                          )}
                        </Fact>
                        <Fact
                          name={
                            <>
                              <Swatch className="border border-border-strong bg-surface-sunken" />
                              File system
                            </>
                          }
                        >
                          {formatBytes(st.disk.filesystem_free_bytes)} free of{" "}
                          {formatBytes(st.disk.filesystem_total_bytes)}
                        </Fact>
                        <Fact name="Measured">
                          <Time iso={st.disk.measured_utc} />
                        </Fact>
                      </Facts>
                    </>
                  )}
                </Panel>
              </div>

              <Panel title="Workers" bodyClassName="p-0">
                {st.workers.length === 0 ? (
                  <div className="px-4">
                    <EmptyState
                      message="No worker is running. Quick runs and Studio sessions wait in the queue until one starts."
                      command="make worker"
                    />
                  </div>
                ) : (
                  <DataTable
                    className="mb-2"
                    label="Workers"
                    data={st.workers}
                    columns={workerColumns(st.worker_stale_s)}
                    getRowId={(w) => w.id}
                    density="compact"
                  />
                )}
              </Panel>

              <Panel title="Recent errors of this API process" bodyClassName="p-0">
                {st.recent_errors.length === 0 ? (
                  <p className="px-4 pt-1 pb-4 text-sm text-ink-muted">
                    No errors logged since the API started.
                  </p>
                ) : (
                  <DataTable
                    className="mb-2"
                    label="Recent errors"
                    data={st.recent_errors}
                    columns={errorColumns}
                    getRowId={(e) => `${e.ts}-${e.logger}-${e.message}`}
                    density="compact"
                  />
                )}
              </Panel>

              <Panel title="Recently failed or interrupted jobs" bodyClassName="p-0">
                {st.recent_failed_jobs.length === 0 ? (
                  <p className="px-4 pt-1 pb-4 text-sm text-ink-muted">
                    No failed or interrupted job.
                  </p>
                ) : (
                  <DataTable
                    className="mb-2"
                    label="Failed jobs"
                    data={st.recent_failed_jobs}
                    columns={failedColumns}
                    getRowId={(j) => j.id}
                    density="compact"
                  />
                )}
              </Panel>
              <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <SourceLine source={source} />
                <span className="text-xs text-ink-muted">
                  Read at {formatClock(status.dataUpdatedAt)}
                </span>
              </div>
            </>
          );
        }}
      </QueryState>
    </>
  );
}
