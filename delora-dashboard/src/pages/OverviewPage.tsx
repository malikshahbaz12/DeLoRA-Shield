/**
 * Overview (I-18): "What happened in this round?" at a glance. The readout strip (counts, how the
 * round divides, the phases with a fact each) · every client's score against the threshold · the
 * spectrum · highest-risk clients · live events · behaviour probe (P1-10). Every number comes from
 * /rounds/{id}, /rounds/{id}/clients or /results.
 *
 * The figures are low and wide so that the first of the highest-risk clients is on screen without
 * scrolling at 1440 x 900.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { Users } from "lucide-react";
import { useMemo } from "react";
import { Link, useNavigate } from "react-router";

import type { ClientRow } from "../api/client";
import { useResults } from "../api/queries";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient, useSelectionSearch } from "../app/useRunSelection";
import { RoundTrace } from "../components/charts/RoundTrace";
import { ScreePreview } from "../components/charts/ScreePreview";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { NoRunsYet } from "../components/round/NoRunsYet";
import { LiveEventList } from "../components/round/LiveEventList";
import { ProbePanel } from "../components/round/ProbePanel";
import { RoundPhaseStepper, ranStage2 } from "../components/round/RoundPhaseStepper";
import { RoundNotice, NotCompared, ranStage1 } from "../components/round/RoundNotice";
import { RoundStrip } from "../components/round/RoundStrip";
import { RoundFacts } from "../components/round/RoundFacts";
import { RoundUnderWay } from "../components/model/RoundUnderWay";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState, StaleNote } from "../components/shared/QueryState";
import { firstReason, ReasonText } from "../components/shared/ReasonText";
import { SpectralFlag, StageCapabilityFlag, StageFlagHeader } from "../components/shared/StageFlag";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { VerdictBar } from "../components/shared/VerdictBar";
import { DataTable } from "../design/primitives/DataTable";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { ChartSkeleton, TableSkeleton } from "../design/primitives/Skeleton";
import {
  formatCount,
  formatDurationMs,
  formatDurationS,
  formatRate,
  formatScore,
} from "../lib/format";
import { VERDICTS, VERDICT_ORDER } from "../lib/verdicts";

const TOP_N = 10;
/** Their panels come out at the same height: the narrow one has a line more under its figure. */
const TRACE_PX = 256;
const SPECTRUM_PX = 176;

const col = createColumnHelper<ClientRow>();
const columns = [
  col.accessor("client_id", { header: "Client", meta: { mono: true } }),
  col.accessor("verdict", {
    header: "Verdict",
    cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" quiet />,
  }),
  col.accessor(firstReason, {
    id: "reason",
    header: "Reason",
    enableSorting: false,
    cell: (c) => <ReasonText reason={c.getValue()} />,
  }),
  col.display({
    id: "flags",
    header: "Flags",
    meta: { headerContent: <StageFlagHeader /> },
    cell: (c) => (
      <span className="flex">
        <SpectralFlag flagged={c.row.original.spectral_flag} compact />
        <StageCapabilityFlag
          stage="stage2"
          label="Temporal"
          flagged={c.row.original.temporal_flag}
          compact
        />
      </span>
    ),
  }),
  col.accessor((c) => (c.scores as Record<string, number>).combined ?? null, {
    id: "combined",
    header: "Combined",
    meta: { numeric: true },
    cell: (c) => formatScore(c.getValue()),
  }),
];

const TONES = {
  ALLOW: "allow",
  QUARANTINE: "quarantine",
  BLOCK: "block",
  REJECT: "reject",
} as const;

export function topRisk(items: readonly ClientRow[], n = TOP_N): ClientRow[] {
  const score = (c: ClientRow) =>
    (c.scores as Record<string, number>).combined ?? Number.NEGATIVE_INFINITY;
  return [...items]
    .sort((a, b) => score(b) - score(a) || a.client_id.localeCompare(b.client_id))
    .slice(0, n);
}

const ANSWERS = "How the firewall judged this round, and what decided it.";

/** What the round's display says first. */
export function roundAnswer(result: {
  n_clients: number;
  verdict_counts: Record<string, number>;
}): string {
  const all = result.n_clients;
  if (all === 0) return "No client sent an update in this round";
  const passed = result.verdict_counts.ALLOW ?? 0;
  if (passed >= all && all === 1) return "The one update passed the firewall";
  if (passed >= all) return `All ${formatCount(all)} updates passed the firewall`;
  return `${formatCount(all - passed)} of ${formatCount(all)} updates stopped at the firewall`;
}

export default function OverviewPage() {
  const { sel, round, clients, source } = useRoundData();
  const results = useResults();
  const [clientId, setClientId] = useSelectedClient();
  const navigate = useNavigate();
  const search = useSelectionSearch();

  const result = round.data?.result;
  const counts = result?.verdict_counts ?? {};
  const skipped = result !== undefined && !ranStage1(result);
  const budget = results.data?.gates.find((g) => g.id === "stage1_time");
  const stage1Ms = result?.stage1_ms ?? null;
  const overBudget =
    budget?.target != null && stage1Ms !== null && stage1Ms / 1000 >= budget.target;
  const top = useMemo(() => topRisk(clients.data?.items ?? []), [clients.data]);
  const selected = clients.data?.items.find((c) => c.client_id === clientId);
  const toClients = (verdict?: string) => {
    const params = new URLSearchParams(search.replace(/^\?/, ""));
    if (verdict !== undefined) params.set("verdict", verdict);
    void navigate({ pathname: "/clients", search: `?${params.toString()}` });
  };

  if (sel.experiments.isSuccess && sel.experiments.data.items.length === 0) {
    return (
      <>
        <PageHeader title="Overview" scope="round" description={ANSWERS} />
        <Panel>
          <NoRunsYet />
        </Panel>
      </>
    );
  }

  const loading = round.isPending;
  // A refresh that failed leaves the last answer on screen, marked as stale.
  const failed = round.isError && round.data === undefined;
  const share = (n: number) =>
    result === undefined || result.n_clients === 0 || n === 0
      ? undefined
      : formatRate(n / result.n_clients);
  const stage2Skipped = clients.data !== undefined && !ranStage2(clients.data.items);
  const headline = result === undefined ? "Reading the round" : roundAnswer(result);
  const readouts = (
    <>
      <VerdictBar counts={counts} />
      <StatStrip label="Round readout" onDisplay>
        <StatTile
          label="Clients"
          value={formatCount(result?.n_clients)}
          loading={loading}
          footnote="sent an update"
          onClick={() => {
            toClients();
          }}
          source={source.round}
        />
        {VERDICT_ORDER.map((v) => {
          const n = counts[v] ?? 0;
          return (
            <StatTile
              key={v}
              label={VERDICTS[v].label}
              icon={VERDICTS[v].icon}
              tone={TONES[v]}
              value={formatCount(n)}
              loading={loading}
              footnote={v === "BLOCK" && stage2Skipped ? "Stage 2 did not run" : share(n)}
              onClick={() => {
                toClients(v);
              }}
              source={source.round}
            />
          );
        })}
        <StatTile
          label="Stage 1 time"
          value={formatDurationMs(stage1Ms)}
          loading={loading}
          source={source.round}
          status={
            budget?.target == null || stage1Ms === null
              ? undefined
              : overBudget
                ? { kind: "warning", text: `Over the ${formatDurationS(budget.target)} budget` }
                : { kind: "pass", text: `Within the ${formatDurationS(budget.target)} budget` }
          }
        />
      </StatStrip>
    </>
  );
  return (
    <>
      <PageHeader
        title="Overview"
        scope="round"
        description={ANSWERS}
        actions={<RoundStrip sel={sel} />}
        facts={<RoundFacts round={sel.roundSummary} />}
      />
      <RunBanners experiment={sel.experiment} />
      <RoundUnderWay sel={sel} />
      <RoundNotice result={round.data?.result} />

      <StaleNote query={round} />
      {failed ? (
        <Panel title="Round">
          <QueryState query={round}>{() => null}</QueryState>
        </Panel>
      ) : (
        <QueryState
          query={clients}
          loadingView={<ChartSkeleton height={248} />}
          frame={(content) => (
            <Display title={headline} foot={readouts}>
              <div className="px-6 py-4">{content}</div>
            </Display>
          )}
          empty={() => skipped}
          emptyView={<NotCompared what="scores" />}
        >
          {(d) =>
            result === undefined ? (
              <Display title={headline} foot={readouts} />
            ) : (
              <RoundTrace
                scores
                display={{ title: headline, foot: readouts }}
                result={result}
                clients={d.items}
                source={source.clients}
                selectedId={clientId}
                onSelect={setClientId}
                height={TRACE_PX}
                link={<Link to={{ pathname: "/clients", search }}>All clients</Link>}
              />
            )
          }
        </QueryState>
      )}

      {!failed && <RoundPhaseStepper round={round.data} clients={clients.data?.items} />}

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-8">
          <Panel
            title="Highest-risk clients"
            description="Top clients by combined score. Select a row for details."
            descriptionBeside
          >
            <QueryState
              query={clients}
              loadingView={<TableSkeleton rows={TOP_N} columns={5} />}
              empty={(d) => d.items.length === 0}
              emptyView={<EmptyState icon={Users} message="No clients in this round." />}
            >
              {() => (
                <DataTable
                  className="-mx-4 -mb-4"
                  label="Highest-risk clients"
                  data={top}
                  columns={columns}
                  getRowId={(c) => c.client_id}
                  selectedId={clientId}
                  onRowActivate={(c) => {
                    setClientId(c.client_id);
                  }}
                  onEscape={() => {
                    setClientId(null);
                  }}
                />
              )}
            </QueryState>
          </Panel>
        </div>
        <div className="min-w-0 space-y-5 xl:col-span-4">
          {!failed && (
            <QueryState
              query={round}
              loadingView={<ChartSkeleton height={240} />}
              frame={(content) => <Panel title="Spectrum">{content}</Panel>}
              empty={() => skipped}
              emptyView={<NotCompared what="spectrum" />}
            >
              {(d) => (
                <ScreePreview
                  panel
                  result={d.result}
                  source={source.round}
                  title="Spectrum"
                  height={SPECTRUM_PX}
                  link={<Link to={{ pathname: "/spectral", search }}>Open Spectral</Link>}
                />
              )}
            </QueryState>
          )}
          <Panel title="Live events">
            <LiveEventList />
          </Panel>
        </div>
      </div>

      <ProbePanel experiment={sel.experiment} />

      <ClientDrawer
        client={selected}
        open={clientId !== null}
        onClose={() => {
          setClientId(null);
        }}
        source={source.clients}
        round={result && clients.data ? { result, clients: clients.data.items } : undefined}
      >
        <ClientEvidence exp={sel.exp} clientId={clientId} round={sel.round} />
      </ClientDrawer>
    </>
  );
}
