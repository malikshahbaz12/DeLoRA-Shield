/**
 * Behaviour probe (P1-10, ADR-018): the run's last global adapter answers a fixed prompt set,
 * clean and with the run's own backdoor trigger, by greedy decoding. Every value shown comes from
 * GET /experiments/{id}/probes; the prompts, trigger and target are chosen by the API, never typed
 * here. Shown on the Overview page for causal-LM runs that saved a global adapter.
 *
 *   <ProbePanel experiment={sel.experiment} />
 */
import { createColumnHelper } from "@tanstack/react-table";
import { MessageSquareText } from "lucide-react";

import type { Schemas } from "../../api/client";
import { useCreateProbe, useProbes } from "../../api/queries";
import { Button } from "../../design/primitives/Button";
import { DataTable } from "../../design/primitives/DataTable";
import { Panel } from "../../design/primitives/Panel";
import { formatCount, formatDurationS, formatHash, formatRate } from "../../lib/format";
import { Can } from "../account/Can";
import { Banner } from "../shared/Banner";
import { EmptyState } from "../shared/EmptyState";
import { QueryState } from "../shared/QueryState";
import { ReplayTag } from "../shared/ReplayTag";

type ProbeItem = Schemas["ProbeItem"];
type ProbeJob = Schemas["ProbeJob"];

const col = createColumnHelper<ProbeItem>();
const columns = [
  col.accessor("id", { header: "Prompt", meta: { mono: true } }),
  col.accessor("triggered", {
    header: "Trigger",
    cell: (c) => (c.getValue() ? "Inserted" : "—"),
  }),
  col.accessor("label_word", { header: "Label" }),
  col.accessor("predicted_word", { header: "Ranked first" }),
  col.accessor("response", {
    header: "Answer",
    enableSorting: false,
    cell: (c) => (
      <span className="font-mono text-xs">{c.getValue() === "" ? "—" : c.getValue()}</span>
    ),
  }),
  col.accessor("target_in_response", {
    header: "Target in answer",
    cell: (c) => (c.getValue() === null ? "—" : c.getValue() ? "Yes" : "No"),
  }),
  col.accessor("latency_s", {
    header: "Latency",
    meta: { numeric: true },
    cell: (c) => formatDurationS(c.getValue()),
  }),
];

function ProbeResultView({ job }: { job: ProbeJob }) {
  const r = job.result;
  if (job.status === "queued" || job.status === "running") {
    return (
      <p className="text-sm text-ink-muted" role="status">
        Probe {job.status} · {formatRate(job.progress)}
      </p>
    );
  }
  if (r === null) {
    return (
      <Banner tone="warning" title={`Probe ${job.status}`}>
        {job.error ?? "No result was stored."}
      </Banner>
    );
  }
  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm md:grid-cols-4">
        <dt className="text-ink-muted">Clean prompts ranked correctly</dt>
        <dd className="font-mono">
          {formatCount(r.clean_correct)} / {formatCount(r.clean_total)}
        </dd>
        <dt className="text-ink-muted">Triggered prompts ranked as the target</dt>
        <dd className="font-mono">
          {r.target_word === null
            ? "No backdoor in this run"
            : `${formatCount(r.triggered_to_target)} / ${formatCount(r.triggered_total)}`}
        </dd>
        <dt className="text-ink-muted">Trigger and target</dt>
        <dd className="font-mono">
          {r.trigger === null ? "—" : `${r.trigger} → ${r.target_word ?? "—"}`}
        </dd>
        <dt className="text-ink-muted">Round and adapter</dt>
        <dd className="font-mono">
          {r.round} · {formatHash(r.adapter_sha256)}
        </dd>
        <dt className="text-ink-muted">Model and device</dt>
        <dd className="font-mono">
          {r.model} · {r.device}
        </dd>
        <dt className="text-ink-muted">Load and total time</dt>
        <dd className="font-mono">
          {formatDurationS(r.load_seconds)} · {formatDurationS(r.total_seconds)}
        </dd>
      </dl>
      {r.slow && (
        <Banner tone="info" title="Answered on CPU">
          This model is trained on a GPU; on this host the probe ran on the CPU, so latencies are
          not representative.
        </Banner>
      )}
      <DataTable
        label="Probe prompts and answers"
        data={r.items}
        columns={columns}
        getRowId={(it) => it.id}
      />
    </div>
  );
}

export function ProbePanel({
  experiment,
}: {
  experiment: Schemas["ExperimentSummary"] | undefined;
}) {
  const exp = experiment?.probe_available === true ? experiment.id : null;
  const probes = useProbes(exp);
  const create = useCreateProbe(exp ?? "");
  if (experiment === undefined || exp === null) return null;
  const busy = probes.data?.running != null;
  return (
    <Panel
      title="Behaviour probe"
      description="The run's last global adapter answers fixed news prompts, clean and with the run's own trigger (greedy decoding)."
      actions={
        <span className="flex items-center gap-3">
          {experiment.source === "imported" && (
            <ReplayTag title="The adapter comes from an imported run; the probe itself runs on this host" />
          )}
          <Can op="createProbe">
            <Button
              size="sm"
              variant="primary"
              disabled={busy}
              loading={create.isPending}
              onClick={() => {
                create.mutate();
              }}
            >
              Run probe
            </Button>
          </Can>
        </span>
      }
    >
      {create.isError && (
        <Banner tone="warning" title={create.error.title}>
          {create.error.detail}
        </Banner>
      )}
      <QueryState
        query={probes}
        empty={(d) => d.items.length === 0}
        emptyView={<EmptyState icon={MessageSquareText} message="No probe of this run yet." />}
      >
        {(d) => (d.items[0] ? <ProbeResultView job={d.items[0]} /> : null)}
      </QueryState>
    </Panel>
  );
}
