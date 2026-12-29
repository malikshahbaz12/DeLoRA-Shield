/**
 * Detection Lab (I-21), the Studio's Quick run tab since I-30 (/studio?mode=quick; /lab
 * redirects there): run a small simulated round through the real firewall and watch it.
 * Real mode (the default) trains LoRA adapters of the configured model (minutes); synthetic mode is a
 * fast preview that generates update vectors (seconds) and is never a result.
 * Lab runs are labelled as such everywhere and never feed reported results.
 * Jobs run on the delora-worker queue (I-27); the form's choices and limits come from
 * GET /api/v1/capabilities.
 * States: lab disabled (403, with the command to enable it), no worker running (jobs wait in the
 * queue), busy (409 names the running job), running (progress from live events, cancel),
 * interrupted (the worker stopped; retry), finished (verdict summary, link to the run).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { createColumnHelper } from "@tanstack/react-table";
import { ChevronRight, Play, RotateCcw, Square } from "lucide-react";
import { useMemo } from "react";
import { useForm, useWatch, Controller } from "react-hook-form";
import { Link, useSearchParams } from "react-router";

import type { ApiError, Schemas } from "../api/client";
import type { LabJobRequest } from "../api/queries";
import {
  useCancelLabJob,
  useCapabilities,
  useCreateLabJob,
  useLabJob,
  useLabJobs,
  useRetryLabJob,
} from "../api/queries";
import { useCan } from "../api/account";
import { Can } from "../components/account/Can";
import { Banner } from "../components/shared/Banner";
import { CopyCommand } from "../components/shared/CopyCommand";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { VerdictBar } from "../components/shared/VerdictBar";
import {
  LAB_DEFAULTS,
  alphaLabel,
  labFormSchema,
  labOptions,
  rangeHint,
  type LabForm,
  type LabOptions,
} from "../components/lab/labForm";
import { latestLine, stepText } from "../components/lab/jobText";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { inputClass } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { Skeleton, TableSkeleton, TextSkeleton } from "../design/primitives/Skeleton";
import { attackLabel } from "../lib/attackNames";
import { cn } from "../lib/cn";
import { formatCount, formatRate, formatTime } from "../lib/format";
import { VERDICT_ORDER, type Verdict } from "../lib/verdicts";

type LabJob = Schemas["LabJob"];
const ACTIVE = new Set(["queued", "running"]);
const JOBS_SOURCE = {
  endpoint: "GET /api/v1/lab/jobs",
  artifact: "the jobs table (DATABASE_URL) and runs/lab/",
};

const MODE_LABEL: Record<LabJobRequest["mode"], string> = {
  real: "Real training",
  synthetic: "Fast preview (synthetic)",
};

const STATUS_LABEL: Record<LabJob["status"], string> = {
  queued: "Queued",
  running: "Running",
  succeeded: "Finished",
  failed: "Failed",
  cancelled: "Cancelled",
  interrupted: "Interrupted",
};

function Field({
  label,
  error,
  hint,
  wide = false,
  children,
}: {
  label: string;
  error?: string | undefined;
  hint?: string;
  /** The whole width of the form: for a choice whose names are long. */
  wide?: boolean;
  children: (ids: { describedBy: string | undefined; invalid: boolean }) => React.ReactNode;
}) {
  const id = label.toLowerCase().replace(/\W+/g, "-");
  const describedBy =
    [error ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className={cn("flex flex-col gap-1 text-sm", wide && "sm:col-span-2")}>
      {children({ describedBy, invalid: error !== undefined })}
      {hint !== undefined && (
        <p id={`${id}-hint`} className="text-xs text-ink-muted">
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

/** The API's reason as a sentence: capital first letter, closing full stop. */
function sentence(text: string): string {
  const t = text.trim();
  const capital = t.charAt(0).toUpperCase() + t.slice(1);
  return /[.!?]$/.test(capital) ? capital : `${capital}.`;
}

function LabFormPanel({
  options,
  disabled,
  onCreated,
}: {
  options: LabOptions;
  disabled: boolean;
  onCreated: (id: string) => void;
}) {
  const create = useCreateLabJob();
  const { limits } = options;
  const { control, register, handleSubmit, formState } = useForm<LabForm>({
    resolver: zodResolver(labFormSchema(options)),
    defaultValues: { ...LAB_DEFAULTS, mode: options.defaultMode },
    mode: "onChange",
  });
  const mode = useWatch({ control, name: "mode" });
  // Read on every render: the form only works out what has been read before, and the button below
  // does not look at isValid while a run is going (it then stayed disabled after the run).
  const { errors: e, isValid } = formState;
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
              wide
              label="Mode"
              hint={
                mode === "synthetic"
                  ? "Generated update vectors through the real firewall, in seconds. A preview, never a result."
                  : `Every client trains a LoRA adapter of ${options.realModel} with the real training code. A round takes minutes.`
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
                  options={options.modes.map((m) => ({ value: m, label: MODE_LABEL[m] }))}
                />
              )}
            </Field>
          )}
        />
        <Controller
          control={control}
          name="attack"
          render={({ field }) => (
            <Field wide label="Attack">
              {() => (
                <Select
                  label="Attack"
                  showLabel
                  stacked
                  value={field.value}
                  onValueChange={(v) => {
                    field.onChange(v);
                  }}
                  options={options.attacks}
                />
              )}
            </Field>
          )}
        />
        <Field label="Clients" error={e.n_clients?.message} hint={rangeHint(limits.n_clients)}>
          {({ describedBy, invalid }) => (
            <label className="flex flex-col gap-1">
              <span className="text-ink-muted">Clients</span>
              <input
                type="number"
                inputMode="numeric"
                min={limits.n_clients.min}
                max={limits.n_clients.max}
                className={inputClass({ invalid, mono: true })}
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
                  options={options.ratios.map((r) => ({ value: String(r), label: formatRate(r) }))}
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
                  options={options.alphas.map((a) => ({
                    value: String(a),
                    label: alphaLabel(a, options.alphas),
                  }))}
                />
              )}
            </Field>
          )}
        />
        <Field label="Rounds" error={e.rounds?.message} hint={rangeHint(limits.rounds)}>
          {({ describedBy, invalid }) => (
            <label className="flex flex-col gap-1">
              <span className="text-ink-muted">Rounds</span>
              <input
                type="number"
                inputMode="numeric"
                min={limits.rounds.min}
                max={limits.rounds.max}
                className={inputClass({ invalid, mono: true })}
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
              <span className="text-ink-muted">Seed</span>
              <input
                type="number"
                inputMode="numeric"
                min={limits.seed.min}
                max={limits.seed.max}
                className={inputClass({ invalid, mono: true })}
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
        disabled={disabled || !isValid}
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
      className="track h-1 w-full bg-border-strong"
    >
      <div
        className="h-full bg-ink transition-[width] duration-200"
        style={{ width: `${String(Math.round(value * 100))}%` }}
      />
    </div>
  );
}

function JobPanel({ id }: { id: string }) {
  const caps = useCapabilities();
  const job = useLabJob(id);
  const cancel = useCancelLabJob();
  const retry = useRetryLabJob();
  const can = useCan();
  return (
    <Panel title="Run" description={<span className="font-mono">{id}</span>}>
      <QueryState query={job}>
        {(j) => {
          const active = ACTIVE.has(j.status);
          const summary = j.summary ?? {};
          return (
            <div className="space-y-4">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <span className="text-base font-medium" data-testid="job-status">
                    {STATUS_LABEL[j.status]}
                  </span>
                  {active && <span className="text-ink-muted">{stepText(j)}</span>}
                  <span className="ml-auto text-ink-muted" title={formatTime(j.created_utc).utc}>
                    Started {formatTime(j.created_utc).local}
                  </span>
                  {active && can("cancelLabJob") && (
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
                {active && (
                  <p className="flex justify-between gap-4 text-xs text-ink-muted">
                    <span className="min-w-0 truncate font-mono" data-testid="job-latest">
                      {latestLine(j.log_tail)}
                    </span>
                    <span className="tabular">{formatRate(j.progress)}</span>
                  </p>
                )}
              </div>
              <dl className="flex flex-wrap gap-x-8 gap-y-3 text-sm" aria-label="Run parameters">
                {(
                  [
                    ["Mode", MODE_LABEL[j.request.mode]],
                    ["Attack", attackWord(caps.data, j.request.attack)],
                    ["Clients", formatCount(j.request.n_clients)],
                    ["Attackers", formatRate(j.request.attacker_ratio)],
                    ["Alpha", String(j.request.dirichlet_alpha)],
                    ["Rounds", formatCount(j.request.rounds)],
                    ...(j.attempt > 1 ? [["Attempt", formatCount(j.attempt)] as const] : []),
                  ] as const
                ).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-ink-muted">{k}</dt>
                    <dd className={/^\d/.test(v) ? "font-mono" : undefined}>{v}</dd>
                  </div>
                ))}
              </dl>
              {j.status === "cancelled" && (
                <p className="text-sm text-ink-muted">Cancelled; partial rounds were deleted.</p>
              )}
              {j.status === "interrupted" ? (
                <Banner
                  tone="warning"
                  title="The run was interrupted"
                  actions={
                    can("retryLabJob") && (
                      <Button
                        size="sm"
                        loading={retry.isPending}
                        onClick={() => {
                          retry.mutate(j.id);
                        }}
                      >
                        <RotateCcw aria-hidden className="size-3.5" />
                        Retry
                      </Button>
                    )
                  }
                >
                  {sentence(j.error ?? "the worker stopped while the run was in progress")} Partial
                  rounds were deleted; Retry runs it again from the first round.
                </Banner>
              ) : (
                j.error !== null && (
                  <Banner tone="warning" title="The run failed">
                    {j.error}
                  </Banner>
                )
              )}
              {retry.error !== null && <ErrorState error={retry.error} />}
              {j.status === "succeeded" && (
                <div className="space-y-3">
                  <h3 className="text-xs font-medium text-ink-muted">Verdicts over all rounds</h3>
                  <VerdictBar counts={summary} />
                  <ul className="flex flex-wrap gap-x-5 gap-y-2" aria-label="Verdict summary">
                    {VERDICT_ORDER.filter((v) => v in summary).map((v: Verdict) => (
                      <li key={v} className="flex items-center gap-2">
                        <VerdictBadge verdict={v} size="sm" />
                        <ProvenanceTooltip
                          plain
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
              <details className="group">
                <summary className="flex cursor-pointer list-none items-center gap-1.5 text-sm text-ink-muted hover:text-ink">
                  <ChevronRight
                    aria-hidden
                    className="size-4 transition-transform group-open:rotate-90"
                  />
                  Log ({formatCount(j.log_tail.length)} lines)
                </summary>
                <pre className="mt-2 max-h-64 overflow-auto rounded-sm bg-surface-sunken p-3 font-mono text-xs">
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

/** An attack in the words of the form above the list. */
const attackWord = (caps: Schemas["Capabilities"] | undefined, id: string) =>
  caps?.attacks.find((a) => a.id === id)?.label ?? attackLabel(id);

const col = createColumnHelper<LabJob>();
const jobColumns = (caps: Schemas["Capabilities"] | undefined) => [
  col.accessor("id", { header: "Job", meta: { mono: true } }),
  col.accessor("status", { header: "Status", cell: (c) => STATUS_LABEL[c.getValue()] }),
  col.accessor((j) => j.request.mode, {
    id: "mode",
    header: "Mode",
    cell: (c) => MODE_LABEL[c.getValue()],
  }),
  col.accessor((j) => attackWord(caps, j.request.attack), { id: "attack", header: "Attack" }),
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
  col.accessor("created_utc", {
    header: "Started",
    cell: (c) => {
      const t = formatTime(c.getValue());
      return <span title={t.utc}>{t.local}</span>;
    },
  }),
];

const NOTICE = (
  <Banner tone="simulated" title="Lab runs are not results">
    Every lab run is labelled as such and is never part of a reported result. Attackers are injected
    by the simulator.
  </Banner>
);
const NEW_RUN = { title: "New run", description: "A small round with a ratio of attackers." };
const RUNS = { title: "Runs", description: "Lab jobs, newest first." };

/** The tab while the API has not said yet what can be run: its three panels at their heights. */
function Reading() {
  return (
    <div className="space-y-6">
      {NOTICE}
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        <Panel {...NEW_RUN} className="xl:col-span-5">
          <div
            role="status"
            aria-label="Loading"
            className="grid h-[472px] grid-cols-2 content-start gap-x-4 gap-y-6"
          >
            {[0, 1, 2, 3, 4, 5, 6].map((field) => (
              <div key={field} className={field < 2 ? "col-span-2" : ""}>
                <Skeleton className="mb-2 h-3 w-24" />
                <Skeleton className="h-control-md" />
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="Run" className="min-w-0 xl:col-span-7">
          <TextSkeleton />
        </Panel>
      </div>
      <Panel {...RUNS}>
        <TableSkeleton className="-mx-4" rows={4} columns={7} />
      </Panel>
    </div>
  );
}

/** The Studio's Quick run tab (I-30): the Detection Lab of I-21, unchanged in behaviour. */
export function QuickRun() {
  const jobs = useLabJobs();
  const caps = useCapabilities();
  const [params, setParams] = useSearchParams();
  const columns = useMemo(() => jobColumns(caps.data), [caps.data]);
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
        <Panel title="The Detection Lab is disabled">
          <div className="space-y-3">
            <p className="text-base">{jobs.error.detail}</p>
            <CopyCommand command="DELORA_LAB_ENABLED=1 make api" />
            {jobs.error.requestId !== null && (
              <p className="font-mono text-xs text-ink-muted">request {jobs.error.requestId}</p>
            )}
          </div>
        </Panel>
      </>
    );
  }

  if (caps.isPending) return <Reading />;

  const busy = jobs.data?.running != null;
  return (
    <div className="space-y-6">
      {NOTICE}
      {caps.data?.lab.enabled === true && !caps.data.lab.worker_online && (
        <Banner
          tone="warning"
          title="No worker is running"
          actions={<CopyCommand command="make worker" />}
        >
          Lab runs wait in the queue until a worker picks them up; make dev starts one with the API.
        </Banner>
      )}
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        <div className="xl:col-span-5">
          <Panel {...NEW_RUN}>
            <QueryState query={caps}>
              {(c) => (
                <Can
                  op="createLabJob"
                  fallback={
                    <p className="text-sm text-ink-muted">
                      Starting runs needs the Operator role. Runs that others start appear here.
                    </p>
                  }
                >
                  <LabFormPanel options={labOptions(c)} disabled={busy} onCreated={setJob} />
                </Can>
              )}
            </QueryState>
            {busy && (
              <p className="mt-3 text-sm text-ink-muted">
                One lab run at a time: wait for the current run or cancel it.
              </p>
            )}
          </Panel>
        </div>
        <div className="min-w-0 xl:col-span-7">
          {selected !== null ? (
            <JobPanel id={selected} />
          ) : (
            <Panel title="Run">
              <EmptyState message="No lab run selected; start one with the form and its progress appears here." />
            </Panel>
          )}
        </div>
      </div>
      <Panel {...RUNS}>
        <QueryState
          query={jobs}
          loadingView={<TableSkeleton className="-mx-4" rows={4} columns={7} />}
          empty={(d) => d.items.length === 0}
          emptyView={<EmptyState message="No lab runs yet." />}
        >
          {(d) => (
            <div className="space-y-3">
              <DataTable
                className="-mx-4"
                label="Lab runs"
                data={d.items}
                columns={columns}
                getRowId={(j) => j.id}
                selectedId={selected}
                onRowActivate={(j) => {
                  setJob(j.id);
                }}
              />
              <SourceLine source={JOBS_SOURCE} />
            </div>
          )}
        </QueryState>
      </Panel>
    </div>
  );
}
