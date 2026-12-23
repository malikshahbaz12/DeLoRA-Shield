/**
 * User activity (I-33, Admin): the user action audit, newest first. Sign-ins, failed sign-ins,
 * lockouts, sign-outs, user changes, Studio and quick-run actions and exports, each with the user,
 * time, client address and request id. Separate from the firewall's audit log (Audit log page),
 * which records verdicts. Filters live in the URL; the readings on top count every kind of action
 * and choose one by a click. A download holds what the filters show.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { useUserActions, type UserActionQuery } from "../api/account";
import { apiBaseUrl } from "../api/client";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { PageHeader } from "../components/shell/PageHeader";
import { Button, buttonClass } from "../design/primitives/Button";
import { CopyableHash } from "../components/shared/CopyableHash";
import { DataTable } from "../design/primitives/DataTable";
import { Input } from "../design/primitives/Input";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { cn } from "../lib/cn";
import { formatCount, formatTime } from "../lib/format";
import {
  ACTION_KINDS,
  actionSentence,
  actionTarget,
  REFUSED,
  type UserAction as Action,
} from "../lib/userActions";

export const ACTIONS_API = "/api/v1/admin/user-actions";
const PAGE_SIZE = 100;

const col = createColumnHelper<Action>();
const columns = [
  col.accessor("ts", {
    header: "Time",
    cell: (c) => {
      const t = formatTime(c.getValue());
      return <span title={t.utc}>{t.local}</span>;
    },
  }),
  col.accessor("user", { header: "User", meta: { mono: true }, cell: (c) => c.getValue() ?? "" }),
  // The one column that gives way, so that the table always fits its panel.
  col.accessor(actionSentence, {
    id: "what",
    header: "What happened",
    meta: { className: "w-full max-w-0 min-w-40" },
    cell: (c) => (
      <span
        className={cn(
          "block truncate max-sm:whitespace-normal",
          REFUSED.includes(c.row.original.action) && "font-medium text-quarantine",
        )}
        title={`${c.getValue()}\n${JSON.stringify(c.row.original.detail)}`}
      >
        {c.getValue()}
      </span>
    ),
  }),
  col.accessor("action", { header: "Action", meta: { mono: true, notOnPhone: true } }),
  col.accessor("target", {
    header: "Target",
    meta: { mono: true, notOnPhone: true },
    cell: (c) => (
      <span className="block max-w-36 truncate" title={c.getValue() ?? undefined}>
        {actionTarget(c.getValue())}
      </span>
    ),
  }),
  col.accessor("ip", {
    header: "Address",
    meta: { mono: true, onlyWide: true },
    cell: (c) => c.getValue() ?? "",
  }),
  col.accessor("request_id", {
    header: "Request id",
    meta: { mono: true, onlyWide: true },
    cell: (c) => {
      const id = c.getValue();
      return id === null ? "" : <CopyableHash value={id} label="request id" />;
    },
  }),
];

/** Every kind of action with its number; a click shows only that kind, another one all again. */
function Kinds({
  counts,
  action,
  choose,
}: {
  counts: Record<string, number> | undefined;
  action: string;
  choose: (prefix: string) => void;
}) {
  const sum = (belongs: (code: string) => boolean) =>
    Object.entries(counts ?? {}).reduce((n, [code, k]) => (belongs(code) ? n + k : n), 0);
  const refused = sum((code) => REFUSED.includes(code));
  return (
    <StatStrip label="Kinds of action">
      {ACTION_KINDS.map(({ prefix, label }) => (
        <StatTile
          key={prefix}
          label={label}
          value={formatCount(sum((code) => code.startsWith(prefix)))}
          loading={counts === undefined}
          pressed={action.startsWith(prefix)}
          onClick={() => {
            choose(action.startsWith(prefix) ? "" : prefix);
          }}
          {...(prefix === "auth." && refused > 0
            ? { status: { kind: "warning", text: `${formatCount(refused)} failed or refused` } }
            : {})}
        />
      ))}
    </StatStrip>
  );
}

export default function UserActivityPage() {
  const [params, setParams] = useSearchParams();
  const user = params.get("user") ?? "";
  const action = params.get("action") ?? "";
  const offset = Math.max(0, Number(params.get("offset") ?? "0") || 0);
  const query: UserActionQuery = {
    limit: PAGE_SIZE,
    offset,
    ...(user !== "" ? { user } : {}),
    ...(action !== "" ? { action } : {}),
  };
  const actions = useUserActions(query);
  // The API matches a whole name, so half a typed one is not asked for.
  const [userDraft, setUserDraft] = useState(user);
  const set = (key: string, value: string) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value === "") next.delete(key);
        else next.set(key, value);
        if (key !== "offset") next.delete("offset");
        return next;
      },
      { replace: true },
    );
  };
  const exportUrl = (format: "csv" | "jsonl") => {
    const asked = new URLSearchParams({ format });
    if (user !== "") asked.set("user", user);
    if (action !== "") asked.set("action", action);
    return `${apiBaseUrl()}${ACTIONS_API}/export?${asked.toString()}`;
  };

  return (
    <>
      <PageHeader
        title="User activity"
        description="What people did in the console, newest first. Firewall verdicts are in the Audit log."
        actions={
          <div className="flex gap-2">
            <a className={buttonClass("secondary", "sm")} href={exportUrl("csv")} download>
              Export CSV
            </a>
            <a className={buttonClass("secondary", "sm")} href={exportUrl("jsonl")} download>
              Export JSONL
            </a>
          </div>
        }
      />
      <Kinds
        counts={actions.data?.counts}
        action={action}
        choose={(prefix) => {
          set("action", prefix);
        }}
      />
      <Panel bodyClassName="p-0 @container">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3 border-b border-border p-4 text-sm">
          <form
            className="flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              set("user", userDraft.trim());
            }}
          >
            <label className="flex items-center gap-2">
              <span className="text-ink-muted">User</span>
              <Input
                type="search"
                data-table-search
                value={userDraft}
                placeholder="Any user"
                widthClass="w-40"
                onChange={(e) => {
                  setUserDraft(e.target.value);
                }}
              />
            </label>
            <Button size="sm" variant="secondary" type="submit">
              Apply
            </Button>
          </form>
          <label className="flex items-center gap-2">
            <span className="text-ink-muted">Action starts with</span>
            <Input
              type="search"
              value={action}
              placeholder="e.g. auth. or studio."
              widthClass="w-56"
              onChange={(e) => {
                set("action", e.target.value.trim());
              }}
            />
          </label>
          {(user !== "" || action !== "") && (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setUserDraft("");
                setParams({}, { replace: true });
              }}
            >
              Clear filters
            </Button>
          )}
        </div>
        <QueryState
          query={actions}
          loadingView={
            <div className="p-4">
              <TableSkeleton />
            </div>
          }
        >
          {(d) => (
            <>
              <div className="pt-2">
                <DataTable
                  label="User actions"
                  data={d.actions}
                  columns={columns}
                  getRowId={(a) => String(a.id)}
                  density="compact"
                  empty={<EmptyState message="No user actions recorded for this selection." />}
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-3 text-sm">
                <div className="flex min-w-0 flex-wrap items-baseline gap-x-4 gap-y-1">
                  <span className="text-ink-muted" data-testid="actions-range">
                    {d.total === 0
                      ? "No actions"
                      : `${formatCount(d.offset + 1)}–${formatCount(d.offset + d.actions.length)} of ${formatCount(d.total)}`}
                  </span>
                  <SourceLine source={{ endpoint: `GET ${ACTIONS_API}` }} />
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={d.offset === 0}
                    onClick={() => {
                      set("offset", String(Math.max(0, d.offset - PAGE_SIZE)));
                    }}
                  >
                    Newer
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={d.offset + d.actions.length >= d.total}
                    onClick={() => {
                      set("offset", String(d.offset + PAGE_SIZE));
                    }}
                  >
                    Older
                  </Button>
                </div>
              </div>
            </>
          )}
        </QueryState>
      </Panel>
    </>
  );
}
