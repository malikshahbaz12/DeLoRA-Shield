/**
 * Aggregator comparison (I-32): one scenario, one roster, one seed, run once per arm (FedAvg,
 * coordinate median, trimmed mean, and the DeLoRA-Shield firewall followed by trimmed mean).
 * Small multiples share their axes, so the arms compare directly. Synthetic mode measures
 * detection only, and the page says so; real mode adds clean test accuracy (CTA) and attack
 * success rate (ASR) after every round. Each arm links to its session and its report.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { CheckCircle2, Square, TriangleAlert } from "lucide-react";
import { Link, useParams } from "react-router";

import { useCan } from "../api/account";
import { apiBaseUrl, type Schemas } from "../api/client";
import { useComparison, useStopComparison } from "../api/queries";
import { Can } from "../components/account/Can";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { ErrorState } from "../components/shared/ErrorState";
import { QueryState } from "../components/shared/QueryState";
import { SimulatedTag } from "../components/shared/SimulatedTag";
import { SmallMultiples } from "../components/studio/SmallMultiples";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { formatCount, formatRate } from "../lib/format";
import { COMPARISON_STATUS, MODE_LABEL, SESSION_STATUS } from "./StudioPage";

type Comparison = Schemas["Comparison"];
type Arm = Schemas["ComparisonArm"];

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : formatRate(v));

function columns(real: boolean) {
  const h = createColumnHelper<Arm>();
  const last = (a: Arm) => a.rounds[a.rounds.length - 1];
  return [
    h.accessor((a) => a.arm.label, { id: "arm", header: "Arm" }),
    h.accessor((a) => SESSION_STATUS[a.session.status], { id: "status", header: "Status" }),
    h.accessor((a) => `${String(a.session.current_round)} / ${String(a.session.rounds)}`, {
      id: "rounds",
      header: "Rounds",
      meta: { numeric: true },
    }),
    h.accessor(
      (a) =>
        `${formatCount(a.matrix.malicious_merged)} of ${formatCount(a.matrix.malicious_merged + a.matrix.malicious_excluded)}`,
      { id: "mal", header: "Malicious merged", meta: { numeric: true } },
    ),
    h.accessor(
      (a) =>
        `${formatCount(a.matrix.honest_excluded)} of ${formatCount(a.matrix.honest_merged + a.matrix.honest_excluded)}`,
      { id: "hon", header: "Honest excluded", meta: { numeric: true } },
    ),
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
          <Link
            className="text-accent underline"
            to={`/studio/sessions/${c.row.original.session.id}`}
          >
            Session
          </Link>
          <Can op="getSessionReport">
            <a
              className="text-accent underline"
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
    return <p className="text-sm text-ink-muted">No round has finished yet.</p>;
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

function Body({ c }: { c: Comparison }) {
  const stop = useStopComparison(c.id);
  const can = useCan();
  const real = c.metrics.includes("asr");
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span data-testid="comparison-status" aria-live="polite">
          {COMPARISON_STATUS[c.status]}
        </span>
        <span className="text-ink-muted">
          {MODE_LABEL[c.mode]} · seed <span className="font-mono">{c.seed}</span> ·{" "}
          {formatCount(c.n_nodes)} nodes, {formatCount(c.n_malicious)} designated malicious ·{" "}
          {formatCount(c.rounds)} rounds
        </span>
        {c.identical ? (
          <span className="inline-flex items-center gap-1" data-testid="identical">
            <CheckCircle2 aria-hidden className="size-4 text-allow" />
            Identical roster and seed in every arm (checked)
          </span>
        ) : (
          <span className="inline-flex items-center gap-1" data-testid="identical">
            <TriangleAlert aria-hidden className="size-4 text-quarantine" />
            The arms no longer share one roster and seed
          </span>
        )}
        <SimulatedTag />
        {c.status === "running" && can("stopComparison") && (
          <Button
            size="sm"
            variant="danger"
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
      <Banner tone={real ? "info" : "not-available"} title={real ? "Real mode" : "Detection only"}>
        {c.note}
      </Banner>
      <Panel
        title="Arms"
        description="Each arm is a session of the same frozen scenario; only the aggregation differs."
      >
        <DataTable
          label="Comparison arms"
          data={c.arms}
          columns={columns(real)}
          getRowId={(a) => a.arm.id}
          density="compact"
        />
      </Panel>
      <Panel
        title="Per round"
        description="Shared axes: every small chart in a row uses one scale."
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
