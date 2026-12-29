/**
 * Audit log (I-22): the experiment's append-only audit.jsonl, one verdict record per line, page by
 * page with a cursor. Filters (verdict, reason, policy, client id, this round only, the current
 * scoring only), the order and the cursor live in the URL. Selecting a record (?line=) shows every
 * field, the other scorings of the client in that round and the record as JSON.
 *
 * A round can be scored again; the log keeps every scoring. Each record says whether it belongs to
 * the scoring that counts, and a line above the table says how many do not (N-4).
 *
 * "Newest first" (?order=newest) makes the first page a live tail: each verdict stands on top a
 * moment after the firewall wrote it.
 *
 * I-26: "/" focuses the client search; saved views, Columns and density in the toolbar; rows
 * multi-select from the keyboard and the selection's evidence hashes can be copied. The log can be
 * exported with the filters, the order and the columns on screen (IF-API-23).
 */
import { ChevronLeft, ChevronRight, CircleAlert, SearchX } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import type { AuditQuery } from "../api/queries";
import { auditExportUrl, useAudit } from "../api/queries";
import { useLiveEvents } from "../app/EventsProvider";
import { prov } from "../app/provenance";
import { missingFor } from "../app/missingRun";
import { useRunSelection } from "../app/useRunSelection";
import { Can } from "../components/account/Can";
import { auditColumns } from "../components/audit/auditColumns";
import { RecordDrawer } from "../components/audit/RecordDrawer";
import { RunFacts } from "../components/round/RoundFacts";
import { MissingRunPage } from "../components/round/MissingRunPage";
import { RunBanners } from "../components/round/RunBanners";
import { PageHeader } from "../components/shell/PageHeader";
import { EmptyState } from "../components/shared/EmptyState";
import { columnChoices, TableViewControls } from "../components/table/TableViewControls";
import { useTableView } from "../components/table/useTableView";
import { ProvenanceTooltip } from "../components/shared/ProvenanceTooltip";
import { QueryState } from "../components/shared/QueryState";
import { Button, buttonClass } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Input } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { formatCount, plural } from "../lib/format";
import { KNOWN_REASON_CODES, reasonLabel } from "../lib/reasons";
import { toast } from "../lib/toast";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../lib/verdicts";

const ALL = "all";
const FILTER_KEYS = [
  "verdict",
  "client_id",
  "reason_code",
  "policy",
  "scope",
  "scoring",
  "order",
] as const;
type AuditParam = (typeof FILTER_KEYS)[number] | "cursor" | "line";
/** What narrows the log; the order does not. */
const NARROWING = FILTER_KEYS.filter((k) => k !== "order");

/** A line or a cursor from the address: null unless it is a whole number from 0. */
function lineNumber(value: string | null): number | null {
  if (value === null || !/^\d+$/.test(value)) return null;
  return Number(value);
}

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
  const policy = params.get("policy");
  if (policy !== null && policy !== "") q.policy = policy;
  if (params.get("scoring") === "current") q.scoring = "current";
  if (params.get("order") === "newest") q.order = "desc";
  const cursor = Number(params.get("cursor"));
  if (Number.isInteger(cursor) && cursor > 0) q.cursor = cursor;
  return q;
}

/** How many of the matching records do not count any more, and the way to those that do. */
function EarlierScorings({
  page,
  onlyCurrent,
}: {
  page: Schemas["AuditPage"];
  onlyCurrent: () => void;
}) {
  if (page.earlier === 0) return null;
  return (
    <p className="border-b border-border px-4 py-2 text-sm">
      {page.earlier === page.total
        ? `All ${formatCount(page.total)} of these records belong to earlier scorings.`
        : `${formatCount(page.earlier)} of these ${formatCount(page.total)} records belong to earlier scorings.`}{" "}
      <span className="text-ink-muted">
        The rounds were scored again later; every other page shows the current scoring.
      </span>{" "}
      <button
        type="button"
        onClick={onlyCurrent}
        className="rounded-sm text-accent underline underline-offset-[3px]"
      >
        Show only the current scoring
      </button>
    </p>
  );
}

/** Line numbers named in the note; the rest is counted. */
const NAMED = 5;

/** Lines of the file that are no record. An evidence log says so instead of leaving them out. */
function UnreadableLines({ lines }: { lines: readonly number[] }) {
  if (lines.length === 0) return null;
  const more = lines.length - NAMED;
  const named =
    lines.slice(0, NAMED).join(", ") + (more > 0 ? ` and ${formatCount(more)} more` : "");
  return (
    <p className="border-b border-border px-4 py-2 text-sm">
      <CircleAlert aria-hidden className="mr-2 inline size-4 align-text-bottom text-quarantine" />
      {plural(lines.length, "line")} of this log cannot be read: {named}.{" "}
      <span className="text-ink-muted">
        A run that is cut off can leave half a line; the other records are complete.
      </span>
    </p>
  );
}

const ANSWERS = "Every verdict the firewall recorded in this run, one line each.";

export default function AuditPage() {
  const sel = useRunSelection();
  const [params, setParams] = useSearchParams();
  const query = auditQuery(params, sel.round);
  const audit = useAudit(sel.exp, query, { keep: true });
  const { status, paused } = useLiveEvents();
  const newestFirst = query.order === "desc";
  const [history, setHistory] = useState<number[]>([]);
  const [clientDraft, setClientDraft] = useState(params.get("client_id") ?? "");
  const view = useTableView("audit", FILTER_KEYS, "compact");
  const variant = sel.experiment?.variant;
  const columns = useMemo(() => auditColumns(variant), [variant]);
  const shownColumns = columns.flatMap((c) =>
    c.id === undefined || view.hidden.includes(c.id) ? [] : [c.id],
  );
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

  const narrowed = NARROWING.some((k) => (params.get(k) ?? "") !== "");
  const clearFilters = () => {
    setClientDraft("");
    update(Object.fromEntries(NARROWING.map((k) => [k, null])));
  };

  // A link to one line opens it, whatever page and filters it arrives with.
  const line = lineNumber(params.get("line"));
  const onPage = audit.data?.items.find((r) => r.line === line);
  const single = useAudit(
    sel.exp,
    { cursor: line ?? 0, limit: 1 },
    { enabled: line !== null && audit.data !== undefined && onPage === undefined },
  );
  const selected = onPage ?? single.data?.items.find((r) => r.line === line);
  const policies = audit.data?.policies ?? [];

  const missing = missingFor(sel);
  if (missing !== null)
    return (
      <MissingRunPage
        title="Audit log"
        scope="experiment"
        description={ANSWERS}
        missing={missing}
        sel={sel}
      />
    );

  return (
    <>
      <PageHeader
        title="Audit log"
        scope="experiment"
        description={ANSWERS}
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
          <Select
            label="Policy"
            value={query.policy ?? ALL}
            onValueChange={(v) => {
              update({ policy: v });
            }}
            options={[
              { value: ALL, label: "Any policy" },
              ...(query.policy == null || policies.includes(query.policy)
                ? policies
                : [...policies, query.policy]
              ).map((v) => ({ value: v, label: v })),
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
                widthClass="w-36"
              />
            </label>
            <Button size="sm" variant="secondary" type="submit">
              Apply
            </Button>
          </form>
          {narrowed && (
            <Button size="sm" variant="ghost" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
          <div className="ml-auto">
            <TableViewControls view={view} columns={columnChoices(columns)} />
          </div>
        </div>
        <div className="flex min-h-12 flex-wrap items-center gap-x-5 gap-y-2 border-b border-border px-4 py-2">
          <Switch
            label="This round only"
            checked={params.get("scope") === "round"}
            disabled={sel.round === null}
            onCheckedChange={(on) => {
              update({ scope: on ? "round" : null });
            }}
          />
          <Switch
            label="Current scoring only"
            checked={query.scoring === "current"}
            onCheckedChange={(on) => {
              update({ scoring: on ? "current" : null });
            }}
          />
          <Switch
            label="Newest first"
            checked={newestFirst}
            onCheckedChange={(on) => {
              update({ order: on ? "newest" : null });
            }}
          />
          {audit.data !== undefined && sel.exp !== null && (
            <div className="ml-auto flex flex-wrap items-center gap-2 text-sm">
              <span className="mr-1 text-ink-muted" role="status">
                {audit.data.total === 1 ? "1 record" : `${formatCount(audit.data.total)} records`}
              </span>
              <Can op="exportAudit">
                {(["csv", "jsonl"] as const).map((format) => (
                  <a
                    key={format}
                    className={buttonClass("secondary", "sm")}
                    href={auditExportUrl(sel.exp ?? "", query, format, shownColumns)}
                    download
                  >
                    Export {format.toUpperCase()}
                  </a>
                ))}
              </Can>
            </div>
          )}
        </div>
        {audit.data !== undefined && (
          <EarlierScorings
            page={audit.data}
            onlyCurrent={() => {
              update({ scoring: "current" });
            }}
          />
        )}
        {audit.data !== undefined && <UnreadableLines lines={audit.data.unreadable} />}
        <div className="p-4 pt-2">
          <QueryState
            query={audit}
            loadingView={<TableSkeleton />}
            empty={(d) => d.items.length === 0}
            emptyView={
              <EmptyState
                icon={SearchX}
                message="No audit records match; clear a filter or pick another experiment."
                {...(narrowed
                  ? {
                      action: (
                        <Button size="sm" onClick={clearFilters}>
                          Clear filters
                        </Button>
                      ),
                    }
                  : {})}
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
                  selectedId={line === null ? null : String(line)}
                  isQuiet={(r) => r.current === false}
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
                      disabled={d.cursor === 0 || query.cursor === undefined}
                      onClick={() => {
                        const prev = history.at(-1) ?? 0;
                        setHistory(history.slice(0, -1));
                        update({ cursor: prev > 0 ? String(prev) : null, line: null }, false);
                      }}
                    >
                      <ChevronLeft aria-hidden className="size-4" />
                      {history.length === 0 && query.cursor !== undefined
                        ? "First page"
                        : "Previous"}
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
        exp={sel.exp ?? ""}
        line={line}
        log={audit.data?.audit_log ?? "audit.jsonl"}
        record={selected}
        query={single}
        onClose={() => {
          update({ line: null }, false);
        }}
      />
    </>
  );
}
