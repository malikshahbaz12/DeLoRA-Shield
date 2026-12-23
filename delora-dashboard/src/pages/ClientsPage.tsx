/**
 * Clients (I-20): every client of the selected round in one table, filterable by verdict, stage
 * and id. Filters live in the URL (?verdict=&stage=&q=) so a filtered view can be shared. Rows are
 * virtualised past VIRTUAL_AFTER rows. Selecting a row opens the drawer with the client's details,
 * history across rounds and audit records.
 *
 * I-26: "/" focuses the id search; saved views, a Columns menu and the density toggle sit in the
 * toolbar; rows multi-select from the keyboard (Space, Shift+Up/Down, Ctrl/Cmd+A) and the
 * selection's ids can be copied.
 */
import { SearchX, Users } from "lucide-react";
import { createColumnHelper } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import type { ClientRow } from "../api/client";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient } from "../app/useRunSelection";
import { ScoreCell } from "../components/charts/ScoreScale";
import { leadScore, type LeadScore } from "../components/charts/statistic";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { RoundStrip } from "../components/round/RoundStrip";
import { RoundFacts } from "../components/round/RoundFacts";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { EmptyState } from "../components/shared/EmptyState";
import { columnChoices, TableViewControls } from "../components/table/TableViewControls";
import { useTableView } from "../components/table/useTableView";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { firstReason, ReasonText } from "../components/shared/ReasonText";
import { StageCapabilityFlag, StageFlag, StageFlagHeader } from "../components/shared/StageFlag";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Input } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { CONFIDENCE_HELP, coordinationText, payloadInfo } from "../lib/attribution";
import { formatCount, formatScore } from "../lib/format";
import { orderedScoreKeys, scoreField } from "../lib/scoreFields";
import { toast } from "../lib/toast";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../lib/verdicts";

const VIRTUAL_AFTER = 50;
const FILTER_KEYS = ["verdict", "stage", "q"] as const;
const ALL = "all";
const STAGES: Record<string, string> = {
  stage0: "Stage 0 (validation)",
  stage1: "Stage 1 (spectral)",
  stage2: "Stage 2 (temporal)",
};

export interface ClientFilters {
  verdict: string | null;
  stage: string | null;
  q: string;
}

export function filterClients(items: readonly ClientRow[], f: ClientFilters): ClientRow[] {
  const q = f.q.trim().toLowerCase();
  return items.filter(
    (c) =>
      (f.verdict === null || c.verdict === f.verdict) &&
      (f.stage === null || c.stage === f.stage) &&
      (q === "" || c.client_id.toLowerCase().includes(q)),
  );
}

const col = createColumnHelper<ClientRow>();

function buildColumns(scoreKeys: string[], attributed: boolean, lead: LeadScore | null) {
  return [
    col.accessor("client_id", { header: "Client", meta: { mono: true } }),
    col.accessor("verdict", {
      header: "Verdict",
      sortingFn: (a, b) =>
        VERDICT_ORDER.indexOf(a.original.verdict) - VERDICT_ORDER.indexOf(b.original.verdict),
      cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" quiet />,
    }),
    col.accessor(firstReason, {
      id: "reason",
      header: "Reason",
      cell: (c) => <ReasonText reason={c.getValue()} />,
    }),
    col.accessor("stage", { header: "Stage", meta: { mono: true } }),
    col.display({
      id: "flags",
      header: "Flags",
      meta: { headerContent: <StageFlagHeader /> },
      cell: (c) => (
        <span className="flex">
          <StageFlag
            label="Spectral"
            state={c.row.original.spectral_flag === true ? "on" : "off"}
            compact
          />
          <StageCapabilityFlag
            stage="stage2"
            label="Temporal"
            flagged={c.row.original.temporal_flag}
            compact
          />
        </span>
      ),
    }),
    // Only when the round's policy ran attribution: otherwise the column would be all blanks.
    ...(attributed
      ? [
          col.accessor((c) => (c.attribution ? payloadInfo(c.attribution).label : ""), {
            id: "attack",
            header: "Suspected attack",
            cell: ({ row }) => {
              const a = row.original.attribution;
              if (!a) return <span className="text-ink-muted">—</span>;
              return (
                <span className="whitespace-nowrap" title={payloadInfo(a).help}>
                  {payloadInfo(a).label}
                </span>
              );
            },
          }),
          col.accessor((c) => (c.attribution ? coordinationText(c.attribution) : ""), {
            id: "coordination",
            header: "Coordination",
            cell: ({ getValue }) => (
              <span className="whitespace-nowrap">{getValue() === "" ? "—" : getValue()}</span>
            ),
          }),
          col.accessor((c) => c.attribution?.confidence, {
            id: "confidence",
            header: "Confidence",
            sortUndefined: "last",
            meta: { numeric: true },
            cell: ({ getValue }) => (
              <span className="font-mono" title={CONFIDENCE_HELP}>
                {formatScore(getValue())}
              </span>
            ),
          }),
          col.accessor((c) => c.attribution?.first_flagged_round ?? "", {
            id: "first_flagged",
            header: "First flagged",
            cell: ({ getValue }) => (
              <span className="font-mono whitespace-nowrap">
                {getValue() === "" ? "—" : getValue()}
              </span>
            ),
          }),
        ]
      : []),
    ...scoreKeys.map((key) =>
      col.accessor((c) => (c.scores as Record<string, number | undefined>)[key] ?? null, {
        id: key,
        header: scoreField(key).label.replace(/ score$/, ""),
        meta: { numeric: true },
        sortUndefined: "last",
        cell: (c) =>
          key === lead?.key ? (
            <ScoreCell
              value={c.getValue()}
              threshold={lead.threshold}
              max={lead.max}
              verdict={c.row.original.verdict}
            />
          ) : (
            formatScore(c.getValue())
          ),
      }),
    ),
    col.accessor("policy_version", { header: "Policy", meta: { mono: true } }),
  ];
}

export default function ClientsPage() {
  const { sel, round, clients, source } = useRoundData();
  const [params, setParams] = useSearchParams();
  const clearFilters = () => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const k of ["verdict", "stage", "q"]) next.delete(k);
        return next;
      },
      { replace: true },
    );
  };
  const [clientId, setClientId] = useSelectedClient();
  const view = useTableView("clients", FILTER_KEYS);
  const [checked, setChecked] = useState<Set<string>>(() => new Set());

  const verdictParam = params.get("verdict");
  const filters: ClientFilters = {
    verdict: verdictParam !== null && verdictParam in VERDICTS ? verdictParam : null,
    stage: params.get("stage"),
    q: params.get("q") ?? "",
  };
  const setFilter = (key: "verdict" | "stage" | "q", value: string | null) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value === null || value === "" || value === ALL) next.delete(key);
        else next.set(key, value);
        return next;
      },
      { replace: true },
    );
  };

  // The id search keeps its own text so fast typing never waits for the URL, whose updates
  // arrive a little later and one by one. A URL value we wrote ourselves is only acknowledged;
  // any other change (Clear filters, a saved view, Back) replaces the text.
  const [qDraft, setQDraft] = useState(filters.q);
  const [qSeen, setQSeen] = useState(filters.q);
  const [qPending, setQPending] = useState<string[]>([]);
  if (filters.q !== qSeen) {
    setQSeen(filters.q);
    const at = qPending.indexOf(filters.q);
    if (at >= 0) {
      setQPending(qPending.slice(at + 1));
    } else {
      setQDraft(filters.q);
      setQPending([]);
    }
  }

  const items = useMemo(() => clients.data?.items ?? [], [clients.data]);
  const scoreKeys = useMemo(() => {
    const keys = new Set<string>();
    for (const c of items) for (const k of Object.keys(c.scores)) keys.add(k);
    return orderedScoreKeys(Object.fromEntries([...keys].map((k) => [k, 0])));
  }, [items]);
  const attributed = items.some((c) => c.attribution);
  const result = round.data?.result;
  const whole = useMemo(() => (result ? { result, clients: items } : undefined), [result, items]);
  const columns = useMemo(
    () => buildColumns(scoreKeys, attributed, leadScore(whole)),
    [scoreKeys, attributed, whole],
  );
  const { verdict, stage, q } = filters;
  const rows = useMemo(
    () => filterClients(items, { verdict, stage, q }),
    [items, verdict, stage, q],
  );
  const selected = clientId === null ? undefined : items.find((c) => c.client_id === clientId);
  const filtered = filters.verdict !== null || filters.stage !== null || filters.q !== "";

  return (
    <>
      <PageHeader
        title="Clients"
        scope="round"
        description="Every client of the round: its verdict, the reason and the scores behind it."
        actions={<RoundStrip sel={sel} />}
        facts={<RoundFacts round={sel.roundSummary} />}
      />
      <RunBanners experiment={sel.experiment} />
      <Panel bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-border p-4">
          <Select
            label="Verdict"
            showLabel
            value={filters.verdict ?? ALL}
            onValueChange={(v) => {
              setFilter("verdict", v);
            }}
            options={[
              { value: ALL, label: "All verdicts" },
              ...VERDICT_ORDER.map((v: Verdict) => ({ value: v, label: VERDICTS[v].label })),
            ]}
          />
          <Select
            label="Stage reached"
            showLabel
            value={filters.stage ?? ALL}
            onValueChange={(v) => {
              setFilter("stage", v);
            }}
            options={[
              { value: ALL, label: "All stages" },
              ...Object.entries(STAGES).map(([value, label]) => ({ value, label })),
            ]}
          />
          <label className="flex items-center gap-2 text-sm">
            <span className="text-ink-muted">Client id</span>
            <Input
              type="search"
              mono
              data-table-search
              value={qDraft}
              onChange={(e) => {
                setQDraft(e.target.value);
                setQPending([...qPending, e.target.value]);
                setFilter("q", e.target.value);
              }}
              placeholder="client-07"
              widthClass="w-48"
            />
          </label>
          {filtered && (
            <Button size="sm" variant="ghost" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <p className="text-sm text-ink-muted" role="status" aria-live="polite">
              <ProvenanceTooltip source={source.clients}>
                {formatCount(rows.length)} of {formatCount(items.length)} clients
              </ProvenanceTooltip>
            </p>
            <TableViewControls view={view} columns={columnChoices(columns)} />
          </div>
        </div>
        <div className="px-4 pt-1">
          <QueryState
            query={clients}
            loadingView={<TableSkeleton rows={12} columns={8} className="-mx-4" />}
            empty={(d) => d.items.length === 0}
            emptyView={<EmptyState icon={Users} message="No clients in this round." />}
          >
            {() => (
              <DataTable
                className="-mx-4"
                label="Clients"
                data={rows}
                columns={columns}
                getRowId={(c) => c.client_id}
                selectedId={clientId}
                onRowActivate={(c) => {
                  setClientId(c.client_id);
                }}
                onEscape={() => {
                  setClientId(null);
                }}
                density={view.density}
                columnVisibility={view.visibility}
                columnSizing={view.sizing}
                onColumnSizingChange={view.setSizing}
                multiSelect={{
                  selected: checked,
                  onChange: setChecked,
                  actions: (ids) => (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        navigator.clipboard.writeText(ids.join("\n")).then(
                          () =>
                            toast(`Copied ${formatCount(ids.length)} client ids.`, {
                              tone: "success",
                            }),
                          () => toast("Could not copy to the clipboard.", { tone: "error" }),
                        );
                      }}
                    >
                      Copy ids
                    </Button>
                  ),
                }}
                initialSorting={[{ id: "client_id", desc: false }]}
                empty={
                  <EmptyState
                    icon={SearchX}
                    message="No clients match these filters."
                    action={
                      <Button size="sm" onClick={clearFilters}>
                        Clear filters
                      </Button>
                    }
                  />
                }
                {...(rows.length > VIRTUAL_AFTER ? { virtualHeight: 600 } : {})}
              />
            )}
          </QueryState>
        </div>
      </Panel>
      <ClientDrawer
        client={selected}
        open={clientId !== null}
        onClose={() => {
          setClientId(null);
        }}
        source={source.clients}
        round={whole}
      >
        <ClientEvidence exp={sel.exp} clientId={clientId} round={sel.round} />
      </ClientDrawer>
    </>
  );
}
