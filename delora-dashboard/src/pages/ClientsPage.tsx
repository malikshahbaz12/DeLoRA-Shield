/**
 * Clients (I-20): every client of the selected round in one table, filterable by verdict, stage,
 * reason, flag and id. Filters live in the URL (?verdict=&stage=&reason=&flag=&q=) so a filtered
 * view can be shared. Rows are virtualised past VIRTUAL_AFTER rows. Selecting a row opens the
 * drawer with the client's details, history across rounds and audit records.
 *
 * I-26: "/" focuses the id search; saved views, a Columns menu and the density toggle sit in the
 * toolbar; rows multi-select from the keyboard (Space, Shift+Up/Down, Ctrl/Cmd+A) and the
 * selection's ids can be copied.
 *
 * "Export CSV" writes the table as it stands: its rows in their order and its visible columns, with
 * the recorded values in full instead of their rounded text (N-7).
 */
import { SearchX, Users } from "lucide-react";
import { createColumnHelper } from "@tanstack/react-table";
import { useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import type { ClientRow } from "../api/client";
import { useRoundData } from "../app/useRoundData";
import { useSelectedClient } from "../app/useRunSelection";
import { Can } from "../components/account/Can";
import { ScoreCell } from "../components/charts/ScoreScale";
import { leadScore, type LeadScore } from "../components/charts/statistic";
import { ClientDrawer } from "../components/clients/ClientDrawer";
import { ClientEvidence } from "../components/clients/ClientEvidence";
import { RoundNotice } from "../components/round/RoundNotice";
import { RoundStrip } from "../components/round/RoundStrip";
import { RoundFacts } from "../components/round/RoundFacts";
import { NoRunsYet } from "../components/round/NoRunsYet";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { EmptyState } from "../components/shared/EmptyState";
import { columnChoices, TableViewControls } from "../components/table/TableViewControls";
import { useTableView } from "../components/table/useTableView";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { firstReason, ReasonText } from "../components/shared/ReasonText";
import { SpectralFlag, StageCapabilityFlag, StageFlagHeader } from "../components/shared/StageFlag";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { Button } from "../design/primitives/Button";
import { DataTable, type TableHandle } from "../design/primitives/DataTable";
import { Input } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { CONFIDENCE_HELP, coordinationText, payloadInfo } from "../lib/attribution";
import { downloadText, toCsv } from "../lib/csv";
import { formatCount, formatScore } from "../lib/format";
import { isDiagnostic, reasonCode, reasonLabel } from "../lib/reasons";
import { orderedScoreKeys, scoreField } from "../lib/scoreFields";
import { STAGES } from "../lib/stages";
import { toast } from "../lib/toast";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../lib/verdicts";

const VIRTUAL_AFTER = 50;
const FILTER_KEYS = ["verdict", "stage", "reason", "flag", "q"] as const;
type FilterKey = (typeof FILTER_KEYS)[number];
const ALL = "all";
const FLAGS = {
  spectral: "Spectral flag",
  temporal: "Temporal flag",
  none: "No flag",
} as const;
type FlagFilter = keyof typeof FLAGS;

export interface ClientFilters {
  verdict: string | null;
  stage: string | null;
  q: string;
  /** A reason code, as recorded. */
  reason?: string | null;
  flag?: FlagFilter | null;
}

/** Everything recorded about why a client got its verdict: Stage 0 rules, then the reasons. */
function recordedReasons(c: ClientRow): string[] {
  return [...c.stage0.rules, ...c.reasons];
}

function hasFlag(c: ClientRow, flag: FlagFilter): boolean {
  const spectral = c.spectral_flag === true;
  const temporal = c.temporal_flag === true;
  return { spectral, temporal, none: !spectral && !temporal }[flag];
}

export function filterClients(items: readonly ClientRow[], f: ClientFilters): ClientRow[] {
  const q = f.q.trim().toLowerCase();
  return items.filter(
    (c) =>
      (f.verdict === null || c.verdict === f.verdict) &&
      (f.stage === null || c.stage === f.stage) &&
      (f.reason == null || recordedReasons(c).some((r) => reasonCode(r) === f.reason)) &&
      (f.flag == null || hasFlag(c, f.flag)) &&
      (q === "" || c.client_id.toLowerCase().includes(q)),
  );
}

/** A flag in a file; the same words as on screen. */
function flagWord(flag: boolean | null | undefined): string {
  if (flag === null || flag === undefined) return "not run";
  return flag ? "flagged" : "clear";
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
      meta: { csv: [{ header: "Reason", value: (c) => recordedReasons(c).join("; ") }] },
      cell: (c) => <ReasonText reason={c.getValue()} />,
    }),
    col.accessor("stage", {
      header: "Stage",
      cell: (c) => <span className="whitespace-nowrap">{STAGES[c.getValue()].name}</span>,
    }),
    col.display({
      id: "flags",
      header: "Flags",
      meta: {
        headerContent: <StageFlagHeader />,
        csv: [
          { header: "Spectral flag", value: (c) => flagWord(c.spectral_flag) },
          { header: "Temporal flag", value: (c) => flagWord(c.temporal_flag) },
        ],
      },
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
        meta: {
          numeric: true,
          csv: [
            {
              header: scoreField(key).label,
              value: (c) => (c.scores as Record<string, number | undefined>)[key],
            },
          ],
        },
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

const ANSWERS = "Every client of the round: its verdict, the reason and the scores behind it.";

export default function ClientsPage() {
  const { sel, round, clients, source } = useRoundData();
  const [params, setParams] = useSearchParams();
  const clearFilters = () => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const k of FILTER_KEYS) next.delete(k);
        return next;
      },
      { replace: true },
    );
  };
  const [clientId, setClientId] = useSelectedClient();
  const view = useTableView("clients", FILTER_KEYS);
  const [checked, setChecked] = useState<Set<string>>(() => new Set());

  const table = useRef<TableHandle>(null);

  const verdictParam = params.get("verdict");
  const flagParam = params.get("flag");
  const filters = {
    verdict: verdictParam !== null && verdictParam in VERDICTS ? verdictParam : null,
    stage: params.get("stage"),
    reason: params.get("reason"),
    flag: flagParam !== null && flagParam in FLAGS ? (flagParam as FlagFilter) : null,
    q: params.get("q") ?? "",
  };
  const setFilter = (key: FilterKey, value: string | null) => {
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
  const lead = useMemo(() => leadScore(whole), [whole]);
  const columns = useMemo(
    () => buildColumns(scoreKeys, attributed, lead),
    [scoreKeys, attributed, lead],
  );
  const { verdict, stage, reason, flag, q } = filters;
  const rows = useMemo(
    () => filterClients(items, { verdict, stage, reason, flag, q }),
    [items, verdict, stage, reason, flag, q],
  );
  // The reasons given in this round, and the one in the address, so that it can be taken back.
  const reasons = useMemo(() => {
    const given = items.flatMap((c) =>
      recordedReasons(c).flatMap((r) => (isDiagnostic(r) ? [] : [reasonCode(r)])),
    );
    return [...new Set(reason === null ? given : [...given, reason])].sort();
  }, [items, reason]);
  const selected = clientId === null ? undefined : items.find((c) => c.client_id === clientId);
  const filtered = FILTER_KEYS.some((k) => (filters[k] ?? "") !== "");
  const exportCsv = () => {
    const shown = table.current?.read();
    if (shown === undefined || sel.exp === null || sel.round === null) return;
    downloadText(`clients-${sel.exp}-${sel.round}.csv`, toCsv(shown.header, shown.rows));
  };

  if (sel.experiments.isSuccess && sel.experiments.data.items.length === 0) {
    return (
      <>
        <PageHeader title="Clients" scope="round" description={ANSWERS} />
        <Panel>
          <NoRunsYet />
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Clients"
        scope="round"
        description={ANSWERS}
        actions={<RoundStrip sel={sel} />}
        facts={<RoundFacts round={sel.roundSummary} />}
      />
      <RunBanners experiment={sel.experiment} />
      <RoundNotice result={round.data?.result} />
      <Panel bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-border p-4">
          <Select
            label="Verdict"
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
            value={filters.stage ?? ALL}
            onValueChange={(v) => {
              setFilter("stage", v);
            }}
            options={[
              { value: ALL, label: "All stages" },
              ...Object.entries(STAGES).map(([value, s]) => ({ value, label: s.full })),
            ]}
          />
          <Select
            label="Reason"
            value={filters.reason ?? ALL}
            onValueChange={(v) => {
              setFilter("reason", v);
            }}
            options={[
              { value: ALL, label: "Any reason" },
              ...reasons.map((c) => ({ value: c, label: reasonLabel(c), hint: c })),
            ]}
          />
          <Select
            label="Flag"
            value={filters.flag ?? ALL}
            onValueChange={(v) => {
              setFilter("flag", v);
            }}
            options={[
              { value: ALL, label: "Any flag" },
              ...Object.entries(FLAGS).map(([value, label]) => ({ value, label })),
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
              widthClass="w-36"
            />
          </label>
          {filtered && (
            <Button size="sm" variant="ghost" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
        </div>
        <div className="flex min-h-12 flex-wrap items-center gap-x-5 gap-y-2 border-b border-border px-4 py-2 text-sm">
          {lead?.threshold != null && (
            <p className="flex items-center gap-2 text-ink-muted">
              <span aria-hidden className="h-3.5 w-0.5 bg-ink" />
              {scoreField(lead.key).label}, threshold {formatScore(lead.threshold)}
            </p>
          )}
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <p className="text-ink-muted" role="status" aria-live="polite">
              {clients.data !== undefined && (
                <ProvenanceTooltip source={source.clients}>
                  {formatCount(rows.length)} of {formatCount(items.length)} clients
                </ProvenanceTooltip>
              )}
            </p>
            <TableViewControls view={view} columns={columnChoices(columns)} />
            <Can op="exportAudit">
              <Button size="sm" onClick={exportCsv} disabled={rows.length === 0}>
                Export CSV
              </Button>
            </Can>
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
                handle={table}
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
