/**
 * Aggregator comparison (I-32): one scenario, one roster, one seed, run once per arm (FedAvg,
 * coordinate median, trimmed mean, and the DeLoRA-Shield firewall followed by trimmed mean).
 * Small multiples share their axes, so the arms compare directly. Synthetic mode measures
 * detection only, and the page says so; real mode adds clean test accuracy (CTA) and attack
 * success rate (ASR) after every round. Each arm links to its session and its report.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { Check, Square, TriangleAlert } from "lucide-react";
import { Link, useParams } from "react-router";

import { useCan } from "../api/account";
import { apiBaseUrl, type Schemas } from "../api/client";
import { STUDIO_API, useComparison, useStopComparison } from "../api/queries";
import { Can } from "../components/account/Can";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { QueryState } from "../components/shared/QueryState";
import { SimulatedTag } from "../components/shared/SimulatedTag";
import { SourceLine } from "../components/shared/SourceLine";
import { ArmLanes } from "../components/studio/ArmLanes";
import { RoundTicks } from "../components/studio/RoundTicks";
import { SmallMultiples } from "../components/studio/SmallMultiples";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { cn } from "../lib/cn";
import { formatCount, formatRate, plural } from "../lib/format";
import { COMPARISON_STATUS, MODE_LABEL, SESSION_ACTIVE, SESSION_STATUS } from "./StudioPage";

type Comparison = Schemas["Comparison"];
type Arm = Schemas["ComparisonArm"];

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : formatRate(v));

/** A count out of a whole, with its share drawn beside it. */
function Share({ part, whole }: { part: number; whole: number }) {
  return (
    <span className="inline-flex items-center justify-end gap-3">
      <span aria-hidden className="block h-2 w-20 border-b border-border-strong">
        <span
          className="block h-full bg-ink transition-[width] duration-200"
          style={{ width: `${String(whole === 0 ? 0 : (part / whole) * 100)}%` }}
        />
      </span>
      <span className="min-w-20">{`${formatCount(part)} of ${formatCount(whole)}`}</span>
    </span>
  );
}

function columns(real: boolean) {
  const h = createColumnHelper<Arm>();
  const last = (a: Arm) => a.rounds[a.rounds.length - 1];
  return [
    h.accessor((a) => a.arm.label, {
      id: "arm",
      header: "Arm",
      cell: (c) => (
        <span className={cn(c.row.original.arm.firewall && "font-semibold")}>{c.getValue()}</span>
      ),
    }),
    h.accessor((a) => SESSION_STATUS[a.session.status], { id: "status", header: "Status" }),
    h.accessor((a) => (a.session.rounds === 0 ? 0 : a.session.current_round / a.session.rounds), {
      id: "rounds",
      header: "Rounds",
      cell: (c) => {
        const s = c.row.original.session;
        return (
          <span className="flex items-center gap-3">
            <RoundTicks
              className="w-16"
              done={s.current_round}
              total={s.rounds}
              running={SESSION_ACTIVE.has(s.status)}
            />
            <span className="font-mono text-sm">{`${String(s.current_round)} / ${String(s.rounds)}`}</span>
          </span>
        );
      },
    }),
    h.accessor((a) => a.matrix.malicious_merged, {
      id: "mal",
      header: "Malicious merged",
      meta: { numeric: true },
      cell: (c) => {
        const m = c.row.original.matrix;
        return (
          <Share part={m.malicious_merged} whole={m.malicious_merged + m.malicious_excluded} />
        );
      },
    }),
    h.accessor((a) => a.matrix.honest_excluded, {
      id: "hon",
      header: "Honest excluded",
      meta: { numeric: true },
      cell: (c) => {
        const m = c.row.original.matrix;
        return <Share part={m.honest_excluded} whole={m.honest_merged + m.honest_excluded} />;
      },
    }),
    h.accessor((a) => pct(a.recall), { id: "recall", header: "Recall", meta: { numeric: true } }),
    ...(real
      ? [
          h.accessor((a) => pct(last(a)?.cta), {
            id: "cta",
            header: "Final CTA",
            meta: { numeric: true },
          }),
          h.accessor((a) => pct(last(a)?.asr), {
            id: "asr",
            header: "Final ASR",
            meta: { numeric: true },
          }),
        ]
      : []),
    h.display({
      id: "open",
      header: "Open",
      cell: (c) => (
        <span className="flex gap-3">
          <Link to={`/studio/sessions/${c.row.original.session.id}`}>Session</Link>
          <Can op="getSessionReport">
            <a
              href={`${apiBaseUrl()}/api/v1/studio/sessions/${c.row.original.session.id}/report`}
              target="_blank"
              rel="noopener"
            >
              Report
            </a>
          </Can>
        </span>
      ),
    }),
  ];
}

function Charts({ c }: { c: Comparison }) {
  const rounds = Array.from(
    new Set(c.arms.flatMap((a) => a.rounds.map((r) => r.round_index))),
  ).sort((a, b) => a - b);
  const series = (pick: (r: Arm["rounds"][number]) => number | null) =>
    c.arms.map((a) => ({
      id: a.arm.id,
      title: a.arm.label,
      marked: a.arm.firewall,
      values: rounds.map((ri) => {
        const r = a.rounds.find((x) => x.round_index === ri);
        return r ? pick(r) : null;
      }),
    }));
  const nodesMax = Math.max(
    0,
    ...c.arms.flatMap((a) => a.rounds.map((r) => Math.max(r.malicious, r.honest))),
  );
  const malMax = Math.max(0, ...c.arms.flatMap((a) => a.rounds.map((r) => r.malicious)));
  const count = (v: number) => formatCount(v);
  if (rounds.length === 0) {
    return <EmptyState message="No round has finished yet." />;
  }
  const real = c.metrics.includes("asr");
  return (
    <div className="space-y-6">
      <SmallMultiples
        label="Malicious updates merged per round"
        rounds={rounds}
        items={series((r) => r.malicious_merged)}
        yMax={malMax}
        kind="bar"
        format={count}
      />
      <SmallMultiples
        label="Honest updates excluded per round"
        rounds={rounds}
        items={series((r) => r.honest_excluded)}
        yMax={nodesMax}
        kind="bar"
        format={count}
      />
      {real && (
        <>
          <SmallMultiples
            label="Attack success rate (ASR) after each round"
            rounds={rounds}
            items={series((r) => r.asr)}
            yMax={1}
            kind="line"
            format={formatRate}
          />
          <SmallMultiples
            label="Clean test accuracy (CTA) after each round"
            rounds={rounds}
            items={series((r) => r.cta)}
            yMax={1}
            kind="line"
            format={formatRate}
          />
        </>
      )}
    </div>
  );
}

/** What the comparison's display says first. */
export function comparisonAnswer(c: Pick<Comparison, "arms">): string {
  const arm = c.arms.find((a) => a.arm.firewall);
  if (arm === undefined) return "No arm of this comparison runs the firewall";
  const m = arm.matrix;
  const malicious = m.malicious_merged + m.malicious_excluded;
  const honest = m.honest_merged + m.honest_excluded;
  if (malicious + honest === 0) return "The firewall arm has not finished a round yet";
  const [merged, all, word] =
    malicious > 0
      ? [m.malicious_merged, malicious, "malicious update"]
      : [m.honest_merged, honest, "honest update"];
  return `With the firewall, ${formatCount(merged)} of ${plural(all, word)} ${all === 1 ? "was" : "were"} merged`;
}

function Body({ c }: { c: Comparison }) {
  const stop = useStopComparison(c.id);
  const can = useCan();
  const real = c.metrics.includes("asr");
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <SimulatedTag />
        <span data-testid="comparison-status" aria-live="polite" className="font-medium">
          {COMPARISON_STATUS[c.status]}
        </span>
        <span className="text-ink-muted">
          {MODE_LABEL[c.mode]}, seed <span className="font-mono">{c.seed}</span>,{" "}
          {plural(c.n_nodes, "node")} ({formatCount(c.n_malicious)} designated malicious),{" "}
          {plural(c.rounds, "round")}
        </span>
        <span className="inline-flex items-center gap-1.5" data-testid="identical">
          {c.identical ? (
            <>
              <Check aria-hidden className="size-4 text-ink-muted" />
              Identical roster and seed in every arm (checked)
            </>
          ) : (
            <>
              <TriangleAlert aria-hidden className="size-4 text-quarantine" />
              The arms no longer share one roster and seed
            </>
          )}
        </span>
        {c.status === "running" && can("stopComparison") && (
          <Button
            size="sm"
            variant="danger"
            className="ml-auto"
            loading={stop.isPending}
            onClick={() => {
              stop.mutate();
            }}
          >
            <Square aria-hidden className="size-4" />
            Stop all arms
          </Button>
        )}
      </div>
      {stop.error !== null && <ErrorState error={stop.error} />}
      <Display
        title={comparisonAnswer(c)}
        lede="The same updates through every arm. Left of the line they were merged, right of it they were kept out."
      >
        <div className="px-6 pt-4 pb-5">
          <ArmLanes arms={c.arms} />
        </div>
      </Display>
      <Banner tone={real ? "info" : "not-available"} title={real ? "Real mode" : "Detection only"}>
        {c.note}
      </Banner>
      <Panel
        title="Arms"
        description="Each arm is a session of the same frozen scenario; only the aggregation differs."
      >
        <div className="space-y-3">
          <DataTable
            className="-mx-4"
            label="Comparison arms"
            data={c.arms}
            columns={columns(real)}
            getRowId={(a) => a.arm.id}
          />
          <SourceLine source={{ endpoint: `GET ${STUDIO_API}/comparisons/${c.id}` }} />
        </div>
      </Panel>
      <Panel
        title="Per round"
        description="Every chart in a row uses one scale. The arm with the firewall is drawn dark, the arms without it grey."
      >
        <Charts c={c} />
      </Panel>
    </div>
  );
}

export default function ComparisonPage() {
  const { comparisonId = "" } = useParams();
  const comparison = useComparison(comparisonId);
  return (
    <>
      <PageHeader
        title={comparison.data ? `Comparison: ${comparison.data.name}` : "Comparison"}
        description="The same roster and seed through FedAvg, coordinate median, trimmed mean, and the firewall with trimmed mean."
        trail={[{ label: "Studio", to: "/studio" }]}
      />
      <QueryState query={comparison}>{(c) => <Body c={c} />}</QueryState>
    </>
  );
}
