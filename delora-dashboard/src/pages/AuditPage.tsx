/**
 * Audit log (I-22): the experiment's append-only audit.jsonl, one verdict record per line, page by
 * page with a cursor. Filters (verdict, client id, reason code, this round only), the order and
 * the cursor live in the URL. Selecting a record shows every field, including the engine's extra
 * evidence.
 *
 * "Newest first" (?order=newest) makes the first page a live tail: each verdict stands on top a
 * moment after the firewall wrote it.
 *
 * I-26: "/" focuses the client search; saved views, Columns and density in the toolbar; rows
 * multi-select from the keyboard and the selection's evidence hashes can be copied.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { ChevronLeft, ChevronRight, SearchX } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import type { AuditQuery } from "../api/queries";
import { useAudit } from "../api/queries";
import type { Schemas } from "../api/client";
import { useLiveEvents } from "../app/EventsProvider";
import { prov } from "../app/provenance";
import { useRunSelection } from "../app/useRunSelection";
import { Section } from "../components/clients/ClientDrawer";
import { RunFacts } from "../components/round/RoundFacts";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { CopyableHash } from "../components/shared/CopyableHash";
import { EmptyState } from "../components/shared/EmptyState";
import { columnChoices, TableViewControls } from "../components/table/TableViewControls";
import { useTableView } from "../components/table/useTableView";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Drawer } from "../design/primitives/Drawer";
import { Input } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { formatCount, formatHash, formatScore, formatTime } from "../lib/format";
import { isDiagnostic, KNOWN_REASON_CODES, reasonLabel, reasonSentence } from "../lib/reasons";
import { orderedScoreKeys, scoreField } from "../lib/scoreFields";
import { toast } from "../lib/toast";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../lib/verdicts";

type AuditRecord = Schemas["AuditRecord"];
const ALL = "all";
type AuditParam = "verdict" | "client_id" | "reason_code" | "scope" | "order" | "cursor" | "line";
const FILTER_KEYS = ["verdict", "client_id", "reason_code", "scope", "order"] as const;

/** URL search params -> the API's audit query. */
export function auditQuery(params: URLSearchParams, round: string | null): AuditQuery {
  const q: AuditQuery = {};
  const verdict = params.get("verdict");
  if (verdict !== null && verdict in VERDICTS) q.verdict = verdict as Verdict;
  const client = params.get("client_id");
  if (client !== null && client !== "") q.client_id = client;
  const reason = params.get("reason_code");
  if (reason !== null && reason !== "") q.reason_code = reason;
  if (params.get("scope") === "round" && round !== null) q.round = round;
  if (params.get("order") === "newest") q.order = "desc";
  const cursor = Number(params.get("cursor"));
  if (Number.isInteger(cursor) && cursor > 0) q.cursor = cursor;
  return q;
}

/** The score the verdict rests on: the projected peer score, or the combined score before it. */
function keyScore(record: AuditRecord): { key: string; value: number } | null {
  const scores = record.scores as Record<string, number | undefined>;
  for (const key of ["projected_peer", "combined"]) {
    const value = scores[key];
    if (value !== undefined) return { key, value };
  }
  return null;
}

const col = createColumnHelper<AuditRecord>();
const columns = [
  col.accessor("line", { header: "Line", meta: { numeric: true } }),
  col.accessor("timestamp", {
    header: "Time",
    meta: { mono: true },
    cell: (c) => <span title={formatTime(c.getValue()).utc}>{formatTime(c.getValue()).local}</span>,
  }),
  col.accessor("round_id", { header: "Round", meta: { mono: true } }),
  col.accessor("client_id", { header: "Client", meta: { mono: true } }),
  col.accessor("verdict", {
    header: "Verdict",
    cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" quiet />,
  }),
  col.accessor((r) => r.reasons.map(reasonLabel).join(", "), {
    id: "reasons",
    header: "Reason",
    cell: ({ row }) => {
      const [first, ...rest] = row.original.reasons;
      const more = rest.filter((r) => !isDiagnostic(r));
      if (first === undefined) return <span className="text-ink-subtle">—</span>;
      return (
        <span title={row.original.reasons.join("\n")}>
          {reasonLabel(first)}
          {more.length > 0 && (
            <span className="text-ink-muted"> and {formatCount(more.length)} more</span>
          )}
        </span>
      );
    },
  }),
  col.accessor((r) => keyScore(r)?.value, {
    id: "score",
    header: "Key score",
    sortUndefined: "last",
    meta: { numeric: true },
    cell: ({ row }) => {
      const score = keyScore(row.original);
      if (score === null) return <span className="text-ink-subtle">—</span>;
      return <span title={scoreField(score.key).label}>{formatScore(score.value)}</span>;
    },
  }),
  col.accessor("policy_version", { header: "Policy", meta: { mono: true } }),
  col.accessor("evidence_hash", {
    header: "Evidence",
    meta: { mono: true },
    enableSorting: false,
    cell: (c) => <span title={c.getValue()}>{formatHash(c.getValue())}</span>,
  }),
  col.accessor("run_tag", {
    header: "Run",
    meta: { mono: true },
    cell: (c) => <span className="text-xs text-ink-muted">{c.getValue() ?? "—"}</span>,
  }),
];

function RecordDrawer({
  record,
  log,
  onClose,
}: {
  record: AuditRecord | undefined;
  log: string;
  onClose: () => void;
}) {
  return (
    <Drawer
      open={record !== undefined}
      onOpenChange={(o) => {
        if (!o) onClose();
      }}
      title={
        <span className="font-mono">{record ? `${log}:${String(record.line)}` : "Record"}</span>
      }
      description={record ? `${record.client_id} in ${record.round_id}` : undefined}
    >
      {record && (
        <>
          <Section title="Verdict">
            <VerdictBadge verdict={record.verdict} />
            <p className="mt-2 font-mono text-sm text-ink-muted">stage: {record.stage}</p>
          </Section>
          <Section title="Scores">
            <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
              {orderedScoreKeys(record.scores).map((k) => (
                <div key={k} className="contents">
                  <dt>{scoreField(k).label}</dt>
                  <dd className="text-right font-mono">
                    {formatScore((record.scores as Record<string, number>)[k])}
                  </dd>
                </div>
              ))}
            </dl>
          </Section>
          <Section title="Why">
            {record.reasons.length === 0 ? (
              <p className="text-sm text-ink-muted">No reasons: the update passed.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {record.reasons.map((r) => (
                  <li key={r}>
                    {reasonSentence(r)}
                    <span className="block font-mono text-xs text-ink-muted">{r}</span>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="Evidence">
            <dl className="space-y-2 text-sm">
              <div>
                <dt className="text-ink-muted">Evidence hash</dt>
                <dd>
                  <CopyableHash value={record.evidence_hash} />
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Policy {record.policy_version}</dt>
                <dd>
                  <CopyableHash value={record.policy_hash} />
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Run</dt>
                <dd className="font-mono break-all">{record.run_tag ?? "—"}</dd>
              </div>
            </dl>
          </Section>
          <Section title="Engine details">
            <pre className="max-h-64 overflow-auto rounded-sm bg-surface-sunken p-2 font-mono text-xs">
              {JSON.stringify(record.extra, null, 2)}
            </pre>
          </Section>
        </>
      )}
    </Drawer>
  );
}

export default function AuditPage() {
  const sel = useRunSelection();
  const [params, setParams] = useSearchParams();
  const query = auditQuery(params, sel.round);
  const audit = useAudit(sel.exp, query);
  const { status, paused } = useLiveEvents();
  const newestFirst = query.order === "desc";
  const [history, setHistory] = useState<number[]>([]);
  const [clientDraft, setClientDraft] = useState(params.get("client_id") ?? "");
  const view = useTableView("audit", FILTER_KEYS, "compact");
  const [checked, setChecked] = useState<Set<string>>(() => new Set());

  const update = (changes: Partial<Record<AuditParam, string | null>>, resetPaging = true) => {
    if (resetPaging) setHistory([]);
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (resetPaging) next.delete("cursor");
        for (const [k, v] of Object.entries(changes)) {
          if (v === null || v === "" || v === ALL) next.delete(k);
          else next.set(k, v);
        }
        return next;
      },
      { replace: resetPaging },
    );
  };

  const lineParam = params.get("line");
  const selected =
    lineParam === null ? undefined : audit.data?.items.find((r) => String(r.line) === lineParam);

  return (
    <>
      <PageHeader
        title="Audit log"
        scope="experiment"
        description="Every verdict the firewall recorded in this run, one line each."
        facts={<RunFacts experiment={sel.experiment} />}
      />
      <RunBanners experiment={sel.experiment} />
      <Panel bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-border p-4">
          <Select
            label="Verdict"
            value={query.verdict ?? ALL}
            onValueChange={(v) => {
              update({ verdict: v });
            }}
            options={[
              { value: ALL, label: "All verdicts" },
              ...VERDICT_ORDER.map((v) => ({ value: v, label: VERDICTS[v].label })),
            ]}
          />
          <Select
            label="Reason"
            value={query.reason_code ?? ALL}
            onValueChange={(v) => {
              update({ reason_code: v });
            }}
            options={[
              { value: ALL, label: "Any reason" },
              ...KNOWN_REASON_CODES.map((c) => ({ value: c, label: reasonLabel(c), hint: c })),
            ]}
          />
          <form
            className="flex items-center gap-2 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              update({ client_id: clientDraft.trim() });
            }}
          >
            <label className="flex items-center gap-2">
              <span className="text-ink-muted">Client id</span>
              <Input
                type="search"
                mono
                data-table-search
                value={clientDraft}
                onChange={(e) => {
                  setClientDraft(e.target.value);
                }}
                placeholder="client-07"
                widthClass="w-40"
              />
            </label>
            <Button size="sm" variant="secondary" type="submit">
              Apply
            </Button>
          </form>
          <Switch
            label="This round only"
            checked={params.get("scope") === "round"}
            disabled={sel.round === null}
            onCheckedChange={(on) => {
              update({ scope: on ? "round" : null });
            }}
          />
          <Switch
            label="Newest first"
            checked={newestFirst}
            onCheckedChange={(on) => {
              update({ order: on ? "newest" : null });
            }}
          />
          <div className="ml-auto">
            <TableViewControls view={view} columns={columnChoices(columns)} />
          </div>
        </div>
        <div className="p-4 pt-2">
          <QueryState
            query={audit}
            loadingView={<TableSkeleton />}
            empty={(d) => d.items.length === 0}
            emptyView={
              <EmptyState
                icon={SearchX}
                message="No audit records match; clear a filter or pick another experiment."
              />
            }
          >
            {(d) => (
              <>
                <DataTable
                  className="-mx-4"
                  label="Audit records"
                  data={d.items}
                  columns={columns}
                  getRowId={(r) => String(r.line)}
                  selectedId={lineParam}
                  onRowActivate={(r) => {
                    update({ line: String(r.line) }, false);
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
                          const hashes = d.items
                            .filter((r) => ids.includes(String(r.line)))
                            .map((r) => r.evidence_hash);
                          navigator.clipboard.writeText(hashes.join("\n")).then(
                            () =>
                              toast(`Copied ${formatCount(hashes.length)} evidence hashes.`, {
                                tone: "success",
                              }),
                            () => toast("Could not copy to the clipboard.", { tone: "error" }),
                          );
                        }}
                      >
                        Copy evidence hashes
                      </Button>
                    ),
                  }}
                  {...(d.items.length > 50 ? { virtualHeight: 600 } : {})}
                />
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm">
                  <p className="text-ink-muted">
                    <ProvenanceTooltip source={prov.audit(d.experiment_id)}>
                      {!newestFirst
                        ? `${formatCount(d.items.length)} records from line ${formatCount(d.cursor)}`
                        : d.cursor === 0
                          ? `${formatCount(d.items.length)} newest records`
                          : `${formatCount(d.items.length)} records before line ${formatCount(d.cursor)}`}
                    </ProvenanceTooltip>{" "}
                    of <span className="font-mono">{d.audit_log}</span>
                    {newestFirst && d.cursor === 0 && (
                      <span>
                        {". "}
                        {paused
                          ? "Live updates are paused."
                          : status === "live"
                            ? "New records appear on top."
                            : "New records appear when the connection is back."}
                      </span>
                    )}
                  </p>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={history.length === 0}
                      onClick={() => {
                        const prev = history.at(-1) ?? 0;
                        setHistory(history.slice(0, -1));
                        update({ cursor: prev > 0 ? String(prev) : null, line: null }, false);
                      }}
                    >
                      <ChevronLeft aria-hidden className="size-4" />
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={d.next_cursor === null}
                      onClick={() => {
                        setHistory([...history, d.cursor]);
                        update({ cursor: String(d.next_cursor), line: null }, false);
                      }}
                    >
                      Next
                      <ChevronRight aria-hidden className="size-4" />
                    </Button>
                  </div>
                </div>
              </>
            )}
          </QueryState>
        </div>
      </Panel>
      <RecordDrawer
        record={selected}
        log={audit.data?.audit_log ?? ""}
        onClose={() => {
          update({ line: null }, false);
        }}
      />
    </>
  );
}
