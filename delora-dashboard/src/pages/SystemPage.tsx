/**
 * System (I-34, Admin): what an operator checks first. Readiness checks, versions and uptime,
 * the job queue, workers with their heartbeat age, disk use of the runs folder, the API's recent
 * error log lines and recently failed or interrupted jobs. Everything comes from
 * GET /api/v1/admin/system, re-read every few seconds.
 */
import { createColumnHelper } from "@tanstack/react-table";

import type { Schemas } from "../api/client";
import { useSystemStatus } from "../api/queries";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { StatTile } from "../components/shared/StatTile";
import { PageHeader } from "../components/shell/PageHeader";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { formatBytes, formatCount, formatDurationS, formatSpanS, formatTime } from "../lib/format";

export const SYSTEM_API = "GET /api/v1/admin/system";
const source = { endpoint: SYSTEM_API };

type Worker = Schemas["WorkerRow"];
type RecentError = Schemas["RecentError"];
type FailedJob = Schemas["FailedJob"];

function Time({ iso }: { iso: string | null | undefined }) {
  const t = formatTime(iso);
  return <span title={t.utc}>{t.local}</span>;
}

const wcol = createColumnHelper<Worker>();
const workerColumns = [
  wcol.accessor("id", { header: "Worker", meta: { mono: true } }),
  wcol.accessor("online", {
    header: "State",
    cell: (c) => (c.getValue() ? "online" : "heartbeat stale"),
  }),
  wcol.accessor("heartbeat_age_s", {
    header: "Heartbeat age",
    cell: (c) => formatDurationS(c.getValue()),
  }),
  wcol.accessor("concurrency", { header: "Concurrency", cell: (c) => formatCount(c.getValue()) }),
  wcol.accessor("hostname", { header: "Host", meta: { mono: true } }),
  wcol.accessor("pid", { header: "PID", meta: { mono: true }, cell: (c) => String(c.getValue()) }),
  wcol.accessor("started_utc", { header: "Started", cell: (c) => <Time iso={c.getValue()} /> }),
];

const ecol = createColumnHelper<RecentError>();
const errorColumns = [
  ecol.accessor("ts", { header: "Time", cell: (c) => <Time iso={c.getValue()} /> }),
  ecol.accessor("logger", { header: "Logger", meta: { mono: true } }),
  ecol.accessor("message", { header: "Message" }),
  ecol.accessor("error_type", {
    header: "Error",
    meta: { mono: true },
    cell: (c) => c.getValue() ?? "",
  }),
  ecol.accessor("request_id", {
    header: "Request id",
    meta: { mono: true },
    cell: (c) => c.getValue() ?? "",
  }),
  ecol.accessor("job_id", { header: "Job", meta: { mono: true }, cell: (c) => c.getValue() ?? "" }),
];

const fcol = createColumnHelper<FailedJob>();
const failedColumns = [
  fcol.accessor("finished_utc", { header: "Ended", cell: (c) => <Time iso={c.getValue()} /> }),
  fcol.accessor("id", { header: "Job", meta: { mono: true } }),
  fcol.accessor("kind", { header: "Kind" }),
  fcol.accessor("status", { header: "Status" }),
  fcol.accessor("error", { header: "Reason", cell: (c) => c.getValue() ?? "" }),
];

const CHECK_LABEL: Record<string, string> = {
  database: "Database",
  worker: "Worker",
  runs_dir: "Runs folder",
};
const CHECK_TEXT: Record<string, string> = {
  ok: "OK",
  fail: "Failing",
  not_required: "Not required",
};

export default function SystemPage() {
  const status = useSystemStatus();
  return (
    <div className="space-y-4">
      <PageHeader
        title="System"
        description="Health of this deployment: readiness, versions, queue, workers, disk and recent errors."
      />
      <QueryState query={status}>
        {(st) => {
          const queued = st.queue.reduce((n, r) => n + r.queued, 0);
          const running = st.queue.reduce((n, r) => n + r.running, 0);
          const online = st.workers.filter((w) => w.online).length;
          return (
            <>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <StatTile
                  label="Readiness"
                  value={st.readiness.status === "ready" ? "Ready" : "Not ready"}
                  tone={st.readiness.status === "ready" ? "allow" : "reject"}
                  source={{ endpoint: "GET /api/v1/readyz" }}
                />
                <StatTile label="Uptime" value={formatSpanS(st.uptime_s)} source={source} />
                <StatTile
                  label="Jobs queued / running"
                  value={`${formatCount(queued)} / ${formatCount(running)}`}
                  source={source}
                />
                <StatTile
                  label="Workers online"
                  value={formatCount(online)}
                  tone={online > 0 ? "neutral" : "quarantine"}
                  source={source}
                />
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <Panel title="Readiness checks">
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                    {Object.entries(st.readiness.checks).map(([name, check]) => (
                      <div key={name} className="contents" data-testid={`check-${name}`}>
                        <dt className="text-ink-muted">{CHECK_LABEL[name] ?? name}</dt>
                        <dd className="text-ink">
                          {CHECK_TEXT[check.status] ?? check.status}
                          {check.detail ? (
                            <span className="text-ink-muted">: {check.detail}</span>
                          ) : null}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </Panel>
                <Panel title="Versions">
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                    <dt className="text-ink-muted">Mode</dt>
                    <dd className="font-mono">{st.deployment_mode}</dd>
                    <dt className="text-ink-muted">API</dt>
                    <dd className="font-mono">{st.versions.api}</dd>
                    <dt className="text-ink-muted">Engine</dt>
                    <dd className="font-mono">{st.versions.engine}</dd>
                    <dt className="text-ink-muted">Python</dt>
                    <dd className="font-mono">{st.versions.python}</dd>
                    <dt className="text-ink-muted">Database</dt>
                    <dd className="font-mono">
                      {st.versions.database}, schema {st.versions.schema_revision ?? "none"}
                      {st.versions.schema_revision !== st.versions.schema_head &&
                        ` (code needs ${st.versions.schema_head ?? "none"})`}
                    </dd>
                    <dt className="text-ink-muted">Started</dt>
                    <dd>
                      <Time iso={st.started_utc} />
                    </dd>
                  </dl>
                </Panel>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <Panel title="Job queue">
                  {st.queue.length === 0 ? (
                    <p className="text-sm text-ink-muted">No job is queued or running.</p>
                  ) : (
                    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                      {st.queue.map((r) => (
                        <div key={r.kind} className="contents">
                          <dt className="font-mono text-ink-muted">{r.kind}</dt>
                          <dd>
                            {formatCount(r.queued)} queued, {formatCount(r.running)} running
                          </dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </Panel>
                <Panel title="Disk use of the runs folder">
                  {st.disk === null ? (
                    <p className="text-sm text-ink-muted">The runs folder does not exist yet.</p>
                  ) : (
                    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                      <dt className="text-ink-muted">Runs</dt>
                      <dd data-testid="runs-bytes">
                        {formatBytes(st.disk.runs_bytes)} in {formatCount(st.disk.runs_files)} files
                      </dd>
                      <dt className="text-ink-muted">File system</dt>
                      <dd>
                        {formatBytes(st.disk.filesystem_free_bytes)} free of{" "}
                        {formatBytes(st.disk.filesystem_total_bytes)}
                      </dd>
                      <dt className="text-ink-muted">Measured</dt>
                      <dd>
                        <Time iso={st.disk.measured_utc} />
                      </dd>
                    </dl>
                  )}
                </Panel>
              </div>

              <Panel title="Workers" bodyClassName="p-0">
                {st.workers.length === 0 ? (
                  <div className="px-3">
                    <EmptyState
                      message="No worker is running. Quick runs and Studio sessions wait in the queue until one starts."
                      command="make worker"
                    />
                  </div>
                ) : (
                  <DataTable
                    label="Workers"
                    data={st.workers}
                    columns={workerColumns}
                    getRowId={(w) => w.id}
                    density="compact"
                  />
                )}
              </Panel>

              <Panel title="Recent errors of this API process" bodyClassName="p-0">
                {st.recent_errors.length === 0 ? (
                  <p className="p-3 text-sm text-ink-muted">
                    No errors logged since the API started.
                  </p>
                ) : (
                  <DataTable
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
                  <p className="p-3 text-sm text-ink-muted">No failed or interrupted job.</p>
                ) : (
                  <DataTable
                    label="Failed jobs"
                    data={st.recent_failed_jobs}
                    columns={failedColumns}
                    getRowId={(j) => j.id}
                    density="compact"
                    caption={<span className="text-xs text-ink-muted">Source: {SYSTEM_API}</span>}
                  />
                )}
              </Panel>
            </>
          );
        }}
      </QueryState>
    </div>
  );
}
