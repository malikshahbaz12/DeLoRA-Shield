/**
 * Overview (I-18): "What happened in this round?" at a glance.
 * Stat row · highest-risk clients · scree preview · live events · behaviour probe (P1-10). Every number comes from
 * /rounds/{id}, /rounds/{id}/clients or /results.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { CircleCheck, FileX, OctagonPause, OctagonX, Timer, Users } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";

import type { ClientRow } from "../api/client";
import { useResults } from "../api/queries";
import { useEventListener } from "../app/EventsProvider";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient, useSelectionSearch } from "../app/useRunSelection";
import { ScreePreview } from "../components/charts/ScreePreview";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { LiveEventList } from "../components/round/LiveEventList";
import { ProbePanel } from "../components/round/ProbePanel";
import { RoundPhaseStepper, ranStage2 } from "../components/round/RoundPhaseStepper";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { StageCapabilityFlag, StageFlag } from "../components/shared/StageFlag";
import { StatTile } from "../components/shared/StatTile";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { formatCount, formatDurationMs, formatDurationS, formatScore } from "../lib/format";
import { reasonCode } from "../lib/reasons";

const TOP_N = 10;

const col = createColumnHelper<ClientRow>();
const columns = [
  col.accessor("client_id", { header: "Client", meta: { mono: true } }),
  col.accessor("verdict", {
    header: "Verdict",
    cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" />,
  }),
  col.display({
    id: "flags",
    header: "Flags",
    cell: (c) => (
      <span className="flex gap-3">
        <StageFlag label="Spectral" state={c.row.original.spectral_flag === true ? "on" : "off"} />
        <StageCapabilityFlag
          stage="stage2"
          label="Temporal"
          flagged={c.row.original.temporal_flag}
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
  col.accessor((c) => c.reasons[0] ?? c.stage0.rules[0] ?? "", {
    id: "reason",
    header: "Reason",
    enableSorting: false,
    cell: (c) => (
      <span className="font-mono text-xs text-ink-muted">
        {c.getValue() === "" ? "—" : reasonCode(c.getValue())}
      </span>
    ),
  }),
];

export function topRisk(items: readonly ClientRow[], n = TOP_N): ClientRow[] {
  const score = (c: ClientRow) =>
    (c.scores as Record<string, number>).combined ?? Number.NEGATIVE_INFINITY;
  return [...items]
    .sort((a, b) => score(b) - score(a) || a.client_id.localeCompare(b.client_id))
    .slice(0, n);
}

export default function OverviewPage() {
  const { sel, round, clients, source } = useRoundData();
  const results = useResults();
  const [clientId, setClientId] = useSelectedClient();
  const [newRound, setNewRound] = useState<string | null>(null);
  const navigate = useNavigate();
  const search = useSelectionSearch();

  useEventListener((event) => {
    if (
      event.type === "round.completed" &&
      event.experiment === sel.exp &&
      event.round !== null &&
      event.round !== sel.round
    ) {
      setNewRound(event.round);
    }
  });

  const result = round.data?.result;
  const counts = result?.verdict_counts ?? {};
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
        <PageHeader
          title="Overview"
          scope="round"
          description="What happened in the selected round."
        />
        <Panel>
          <EmptyState
            message="No runs yet; run the demo and its rounds appear here."
            command="make demo"
          />
        </Panel>
      </>
    );
  }

  const tileLoading = round.isPending;
  return (
    <>
      <PageHeader
        title="Overview"
        scope="round"
        description={
          sel.exp !== null && sel.round !== null ? (
            <span className="font-mono text-sm">
              {sel.exp} · {sel.round}
            </span>
          ) : (
            "What happened in the selected round."
          )
        }
      />
      <RunBanners experiment={sel.experiment} />
      {newRound !== null && (
        <Banner
          tone="info"
          title="New round available"
          actions={
            <Button
              size="sm"
              onClick={() => {
                sel.setRound(newRound);
                setNewRound(null);
              }}
            >
              View
            </Button>
          }
        >
          <span className="font-mono">{newRound}</span>
        </Banner>
      )}
      <RoundPhaseStepper round={round.data} clients={clients.data?.items} />

      {round.isError ? (
        <Panel title="Round">
          <QueryState query={round}>{() => null}</QueryState>
        </Panel>
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <StatTile
            label="Clients"
            icon={Users}
            value={formatCount(result?.n_clients)}
            loading={tileLoading}
            onClick={() => {
              toClients();
            }}
            source={source.round}
          />
          <StatTile
            label="Allowed"
            icon={CircleCheck}
            tone="allow"
            value={formatCount(counts.ALLOW ?? 0)}
            loading={tileLoading}
            onClick={() => {
              toClients("ALLOW");
            }}
            source={source.round}
          />
          <StatTile
            label="Quarantined"
            icon={OctagonPause}
            tone="quarantine"
            value={formatCount(counts.QUARANTINE ?? 0)}
            loading={tileLoading}
            onClick={() => {
              toClients("QUARANTINE");
            }}
            source={source.round}
          />
          <StatTile
            label="Rejected"
            icon={FileX}
            tone="reject"
            value={formatCount(counts.REJECT ?? 0)}
            loading={tileLoading}
            onClick={() => {
              toClients("REJECT");
            }}
            source={source.round}
          />
          <StatTile
            label="Blocked"
            icon={OctagonX}
            tone="block"
            value={formatCount(counts.BLOCK ?? 0)}
            loading={tileLoading}
            onClick={() => {
              toClients("BLOCK");
            }}
            source={source.round}
            {...(clients.data !== undefined && !ranStage2(clients.data.items)
              ? { footnote: "Stage 2 did not run" }
              : {})}
          />
          <StatTile
            label="Stage 1 time"
            icon={Timer}
            value={formatDurationMs(stage1Ms)}
            loading={tileLoading}
            source={source.round}
            status={
              budget?.target == null || stage1Ms === null
                ? undefined
                : overBudget
                  ? { kind: "warning", text: `Over the ${formatDurationS(budget.target)} budget` }
                  : { kind: "pass", text: `Within the ${formatDurationS(budget.target)} budget` }
            }
          />
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <Panel
            title="Highest-risk clients"
            description="Top clients by combined score. Select a row for details."
            actions={
              <Link to={{ pathname: "/clients", search }} className="text-sm">
                All clients
              </Link>
            }
            bodyClassName="p-0"
          >
            <div className="p-4 pt-2">
              <QueryState
                query={clients}
                empty={(d) => d.items.length === 0}
                emptyView={<EmptyState icon={Users} message="No clients in this round." />}
              >
                {() => (
                  <DataTable
                    className="-mx-4"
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
            </div>
          </Panel>
        </div>
        <div className="space-y-6 xl:col-span-4">
          <Panel
            title="Spectrum"
            actions={
              <Link to={{ pathname: "/spectral", search }} className="text-sm">
                Open Spectral
              </Link>
            }
          >
            <QueryState query={round}>
              {(d) => <ScreePreview result={d.result} source={source.round} title="Eigenvalues" />}
            </QueryState>
          </Panel>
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
      >
        <ClientEvidence exp={sel.exp} clientId={clientId} round={sel.round} />
      </ClientDrawer>
    </>
  );
}
