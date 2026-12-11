/**
 * Detection Lab (I-21): run a small simulated round through the real firewall and watch it.
 * Synthetic mode generates update vectors (seconds); real mode trains the tiny model (minutes).
 * Lab runs are labelled as such everywhere and never feed reported results.
 * States: lab disabled (403, with the command to enable it), busy (409 names the running job),
 * running (progress from live events, cancel), finished (verdict summary, link to the run).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { createColumnHelper } from "@tanstack/react-table";
import { FlaskConical, Play, Square } from "lucide-react";
import { useForm, useWatch, Controller } from "react-hook-form";
import { Link, useSearchParams } from "react-router";

import type { ApiError, Schemas } from "../api/client";
import { useCancelLabJob, useCreateLabJob, useLabJob, useLabJobs } from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { CopyCommand } from "../components/shared/CopyCommand";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import {
  ALPHAS,
  ATTACKS,
  ATTACK_LABEL,
  LAB_DEFAULTS,
  RATIOS,
  labFormSchema,
  type LabForm,
} from "../components/lab/labForm";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { cn } from "../lib/cn";
import { formatCount, formatRate, formatTime } from "../lib/format";
import { VERDICT_ORDER, type Verdict } from "../lib/verdicts";

type LabJob = Schemas["LabJob"];
const ACTIVE = new Set(["queued", "running"]);
const JOBS_SOURCE = {
  endpoint: "GET /api/v1/lab/jobs",
  artifact: "lab job state (API memory) and runs/lab/",
};

const STATUS_LABEL: Record<LabJob["status"], string> = {
  queued: "Queued",
  running: "Running",
  succeeded: "Finished",
  failed: "Failed",
  cancelled: "Cancelled",
};

function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string;
  error?: string | undefined;
  hint?: string;
  children: (ids: { describedBy: string | undefined; invalid: boolean }) => React.ReactNode;
}) {
  const id = label.toLowerCase().replace(/\W+/g, "-");
  const describedBy =
    [error ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1 text-sm">
      {children({ describedBy, invalid: error !== undefined })}
      {hint !== undefined && (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error !== undefined && (
        <p id={`${id}-err`} className="text-xs text-block" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

const inputClass = (invalid: boolean) =>
  cn(
    "h-8 w-full rounded-sm border bg-surface px-2 font-mono text-sm",
    invalid ? "border-block" : "border-border",
  );

function LabFormPanel({
  disabled,
  onCreated,
}: {
  disabled: boolean;
  onCreated: (id: string) => void;
}) {
  const create = useCreateLabJob();
  const { control, register, handleSubmit, formState } = useForm<LabForm>({
    resolver: zodResolver(labFormSchema),
    defaultValues: LAB_DEFAULTS,
    mode: "onChange",
  });
  const mode = useWatch({ control, name: "mode" });
  const e = formState.errors;
  const submit = handleSubmit((values) => {
    create.mutate(values, {
      onSuccess: (job) => {
        onCreated(job.id);
      },
    });
  });
  const err: ApiError | null = create.error;
  return (
    <form
      onSubmit={(ev) => {
        void submit(ev);
      }}
      noValidate
      aria-label="New lab run"
      className="space-y-4"
    >
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Controller
          control={control}
          name="mode"
          render={({ field }) => (
            <Field
              label="Mode"
              hint={
                mode === "synthetic"
                  ? "Generated update vectors through the real firewall; seconds."
                  : "Trains the tiny model with the real training code; minutes."
              }
            >
              {() => (
                <Select
                  label="Mode"
                  showLabel
                  stacked
                  value={field.value}
                  onValueChange={(v) => {
                    field.onChange(v);
                  }}
                  options={[
                    { value: "synthetic", label: "Synthetic" },
                    { value: "real", label: "Real (tiny model)" },
                  ]}
                />
              )}
            </Field>
          )}
        />
        <Controller
          control={control}
          name="attack"
          render={({ field }) => (
            <Field label="Attack">
              {() => (
                <Select
                  label="Attack"
                  showLabel
                  stacked
                  value={field.value}
                  onValueChange={(v) => {
                    field.onChange(v);
                  }}
                  options={ATTACKS.map((a) => ({ value: a, label: ATTACK_LABEL[a] }))}
                />
              )}
            </Field>
          )}
        />
        <Field label="Clients" error={e.n_clients?.message} hint="5 to 20">
          {({ describedBy, invalid }) => (
            <label className="flex flex-col gap-1">
              <span className="text-muted">Clients</span>
              <input
                type="number"
                inputMode="numeric"
                min={5}
                max={20}
                className={inputClass(invalid)}
                aria-invalid={invalid}
                aria-describedby={describedBy}
                {...register("n_clients", { valueAsNumber: true })}
              />
            </label>
          )}
        </Field>
        <Controller
          control={control}
          name="attacker_ratio"
          render={({ field }) => (
            <Field label="Attacker ratio" error={e.attacker_ratio?.message}>
              {() => (
                <Select
                  label="Attacker ratio"
                  showLabel
                  stacked
                  value={String(field.value)}
                  onValueChange={(v) => {
                    field.onChange(Number(v));
                  }}
                  options={RATIOS.map((r) => ({ value: String(r), label: formatRate(r) }))}
                />
              )}
            </Field>
          )}
        />
        <Controller
          control={control}
          name="dirichlet_alpha"
          render={({ field }) => (
            <Field label="Label skew" hint="Lower means more skewed client data.">
              {() => (
                <Select
                  label="Label skew (Dirichlet alpha)"
                  showLabel
                  stacked
                  value={String(field.value)}
                  onValueChange={(v) => {
                    field.onChange(Number(v));
                  }}
                  options={ALPHAS.map((a) => ({
                    value: String(a),
                    label:
                      a === 0.1
                        ? `${String(a)} (high skew)`
                        : a === 1
                          ? `${a.toFixed(1)} (near IID)`
                          : String(a),
                  }))}
                />
              )}
            </Field>
          )}
        />
        <Field label="Rounds" error={e.rounds?.message} hint="1 to 5">
          {({ describedBy, invalid }) => (
            <label className="flex flex-col gap-1">
              <span className="text-muted">Rounds</span>
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={5}
                className={inputClass(invalid)}
                aria-invalid={invalid}
                aria-describedby={describedBy}
                {...register("rounds", { valueAsNumber: true })}
              />
            </label>
          )}
        </Field>
        <Field label="Seed" error={e.seed?.message}>
          {({ describedBy, invalid }) => (
            <label className="flex flex-col gap-1">
              <span className="text-muted">Seed</span>
              <input
                type="number"
                inputMode="numeric"
                min={0}
                className={inputClass(invalid)}
                aria-invalid={invalid}
                aria-describedby={describedBy}
                {...register("seed", { valueAsNumber: true })}
              />
            </label>
          )}
        </Field>
      </div>
      {err !== null &&
        (err.status === 409 ? (
          <Banner tone="warning" title="A lab run is already in progress">
            {err.detail}
          </Banner>
        ) : (
          <ErrorState error={err} />
        ))}
      <Button
        type="submit"
        variant="primary"
        loading={create.isPending}
        disabled={disabled || !formState.isValid}
      >
        <Play aria-hidden className="size-4" />
        Start run
      </Button>
    </form>
  );
}

function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(value * 100)}
      className="h-2 w-full rounded-sm bg-surface-muted"
    >
      <div
        className="h-2 rounded-sm bg-accent"
        style={{ width: `${String(Math.round(value * 100))}%` }}
      />
    </div>
  );
}

function JobPanel({ id }: { id: string }) {
  const job = useLabJob(id);
  const cancel = useCancelLabJob();
  return (
    <Panel title="Run" description={<span className="font-mono">{id}</span>}>
      <QueryState query={job}>
        {(j) => {
          const active = ACTIVE.has(j.status);
          const summary = j.summary ?? {};
          return (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-base font-medium" data-testid="job-status">
                  {STATUS_LABEL[j.status]}
                </span>
                {j.step !== null && (
                  <span className="font-mono text-sm text-muted">step: {j.step}</span>
                )}
                <span
                  className="ml-auto font-mono text-xs text-muted"
                  title={formatTime(j.created_utc).utc}
                >
                  started {formatTime(j.created_utc).local}
                </span>
                {active && (
                  <Button
                    size="sm"
                    variant="danger"
                    loading={cancel.isPending}
                    onClick={() => {
                      cancel.mutate(j.id);
                    }}
                  >
                    <Square aria-hidden className="size-3.5" />
                    Cancel
                  </Button>
                )}
              </div>
              <Progress value={j.progress} label="Run progress" />
              <dl
                className="grid grid-cols-3 gap-x-4 gap-y-1 text-sm sm:grid-cols-6"
                aria-label="Run parameters"
              >
                {(
                  [
                    ["Mode", j.request.mode],
                    ["Attack", j.request.attack],
                    ["Clients", formatCount(j.request.n_clients)],
                    ["Attackers", formatRate(j.request.attacker_ratio)],
                    ["Alpha", String(j.request.dirichlet_alpha)],
                    ["Rounds", formatCount(j.request.rounds)],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-muted">{k}</dt>
                    <dd className="font-mono">{v}</dd>
                  </div>
                ))}
              </dl>
              {j.status === "cancelled" && (
                <p className="text-sm text-muted">Cancelled; partial rounds were deleted.</p>
              )}
              {j.error !== null && (
                <Banner tone="warning" title="The run failed">
                  {j.error}
                </Banner>
              )}
              {j.status === "succeeded" && (
                <div className="space-y-2">
                  <p className="text-sm text-muted">Verdicts over all rounds</p>
                  <ul className="flex flex-wrap gap-4" aria-label="Verdict summary">
                    {VERDICT_ORDER.filter((v) => v in summary).map((v: Verdict) => (
                      <li key={v} className="flex items-center gap-2">
                        <VerdictBadge verdict={v} size="sm" />
                        <ProvenanceTooltip
                          source={{
                            endpoint: `GET /api/v1/lab/jobs/${j.id}`,
                            artifact: "summary over the run's round_result.json files",
                          }}
                        >
                          <span className="font-mono">{formatCount(summary[v])}</span>
                        </ProvenanceTooltip>
                      </li>
                    ))}
                  </ul>
                  {j.experiment_id !== null && (
                    <p className="flex flex-wrap gap-4 text-sm">
                      <Link to={{ pathname: "/", search: `?exp=${j.experiment_id}` }}>
                        Open in Overview
                      </Link>
                      <Link to={{ pathname: "/spectral", search: `?exp=${j.experiment_id}` }}>
                        Open in Spectral
                      </Link>
                    </p>
                  )}
                </div>
              )}
              <details>
                <summary className="cursor-pointer text-sm">
                  Log ({formatCount(j.log_tail.length)} lines)
                </summary>
                <pre className="mt-2 max-h-64 overflow-auto rounded-sm bg-surface-muted p-2 font-mono text-xs">
                  {j.log_tail.join("\n")}
                </pre>
              </details>
            </div>
          );
        }}
      </QueryState>
    </Panel>
  );
}

const col = createColumnHelper<LabJob>();
const jobColumns = [
  col.accessor("id", { header: "Job", meta: { mono: true } }),
  col.accessor("status", { header: "Status", cell: (c) => STATUS_LABEL[c.getValue()] }),
  col.accessor((j) => j.request.mode, { id: "mode", header: "Mode" }),
  col.accessor((j) => j.request.attack, { id: "attack", header: "Attack", meta: { mono: true } }),
  col.accessor((j) => j.request.n_clients, { id: "n", header: "Clients", meta: { numeric: true } }),
  col.accessor((j) => j.request.attacker_ratio, {
    id: "ratio",
    header: "Attackers",
    meta: { numeric: true },
    cell: (c) => formatRate(c.getValue()),
  }),
  col.accessor((j) => j.request.rounds, {
    id: "rounds",
    header: "Rounds",
    meta: { numeric: true },
  }),
];

export default function LabPage() {
  const jobs = useLabJobs();
  const [params, setParams] = useSearchParams();
  const selected = params.get("job") ?? jobs.data?.running ?? jobs.data?.items[0]?.id ?? null;
  const setJob = (id: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("job", id);
      return next;
    });
  };

  if (jobs.isError && jobs.error.status === 403) {
    return (
      <>
        <PageHeader
          title="Detection Lab"
          description="Run a small simulated round through the real firewall."
        />
        <Panel title="The Detection Lab is disabled">
          <div className="space-y-3">
            <p className="text-base">{jobs.error.detail}</p>
            <CopyCommand command="DELORA_LAB_ENABLED=1 make api" />
            {jobs.error.requestId !== null && (
              <p className="font-mono text-xs text-muted">request {jobs.error.requestId}</p>
            )}
          </div>
        </Panel>
      </>
    );
  }

  const busy = jobs.data?.running != null;
  return (
    <>
      <PageHeader
        title="Detection Lab"
        description="Run a small simulated round through the real firewall and watch the verdicts."
      />
      <Banner tone="simulated" title="Lab runs are not results">
        Every lab run is labelled as such and is never part of a reported result. Attackers are
        injected by the simulator.
      </Banner>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-5">
          <Panel
            title="New run"
            actions={<FlaskConical aria-hidden className="size-4 text-muted" />}
          >
            <LabFormPanel disabled={busy} onCreated={setJob} />
            {busy && (
              <p className="mt-3 text-sm text-muted">
                One lab run at a time: wait for the current run or cancel it.
              </p>
            )}
          </Panel>
        </div>
        <div className="space-y-4 xl:col-span-7">
          {selected !== null ? (
            <JobPanel id={selected} />
          ) : (
            <Panel title="Run">
              <EmptyState
                title="No lab runs yet"
                body="Start a run with the form; its progress appears here."
              />
            </Panel>
          )}
          <Panel title="Runs" description="Lab jobs since the API started." bodyClassName="p-0">
            <div className="p-4 pt-2">
              <QueryState
                query={jobs}
                empty={(d) => d.items.length === 0}
                emptyView={<EmptyState title="No lab runs yet" />}
              >
                {(d) => (
                  <DataTable
                    label="Lab runs"
                    data={d.items}
                    columns={jobColumns}
                    getRowId={(j) => j.id}
                    selectedId={selected}
                    onRowActivate={(j) => {
                      setJob(j.id);
                    }}
                    caption={
                      <span className="text-xs text-muted">Source: {JOBS_SOURCE.endpoint}</span>
                    }
                  />
                )}
              </QueryState>
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
