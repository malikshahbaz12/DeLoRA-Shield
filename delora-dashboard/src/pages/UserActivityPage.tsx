/**
 * User activity (I-33, Admin): the user action audit, newest first. Sign-ins, failed sign-ins,
 * lockouts, sign-outs, user changes, Studio and quick-run actions and exports, each with the user,
 * time, client address and request id. Separate from the firewall's audit log (Audit log page),
 * which records verdicts. Filters live in the URL; the whole log downloads as CSV or JSONL.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { useSearchParams } from "react-router";

import { useUserActions, type UserActionQuery } from "../api/account";
import { apiBaseUrl, type Schemas } from "../api/client";
import { LabeledInput } from "../components/account/LabeledInput";
import { QueryState } from "../components/shared/QueryState";
import { PageHeader } from "../components/shell/PageHeader";
import { Button, buttonClass } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { formatCount, formatTime } from "../lib/format";

type Action = Schemas["UserAction"];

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
  col.accessor("action", { header: "Action", meta: { mono: true } }),
  col.accessor("target", {
    header: "Target",
    meta: { mono: true },
    cell: (c) => c.getValue() ?? "",
  }),
  col.accessor((a) => JSON.stringify(a.detail), {
    id: "detail",
    header: "Detail",
    meta: { mono: true },
    cell: (c) => (c.getValue() === "{}" ? "" : c.getValue()),
  }),
  col.accessor("ip", { header: "Address", meta: { mono: true }, cell: (c) => c.getValue() ?? "" }),
  col.accessor("request_id", {
    header: "Request id",
    meta: { mono: true },
    cell: (c) => c.getValue() ?? "",
  }),
];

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
  const exportUrl = (format: "csv" | "jsonl") =>
    `${apiBaseUrl()}${ACTIONS_API}/export?format=${format}`;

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
      <Panel title="Filters">
        <div className="grid gap-3 md:grid-cols-2">
          <LabeledInput
            label="User"
            value={user}
            placeholder="any"
            onChange={(e) => {
              set("user", e.target.value.trim());
            }}
          />
          <LabeledInput
            label="Action starts with"
            value={action}
            placeholder="e.g. auth. or studio."
            onChange={(e) => {
              set("action", e.target.value.trim());
            }}
          />
        </div>
      </Panel>
      <Panel title="Actions" bodyClassName="p-0">
        <QueryState query={actions}>
          {(d) => (
            <>
              <DataTable
                label="User actions"
                data={d.actions}
                columns={columns}
                getRowId={(a) => String(a.id)}
                density="compact"
                caption={<span className="text-xs text-ink-muted">Source: GET {ACTIONS_API}</span>}
              />
              <div className="flex items-center justify-between border-t border-border p-3 text-sm">
                <span className="text-ink-muted" data-testid="actions-range">
                  {d.total === 0
                    ? "No actions"
                    : `${formatCount(d.offset + 1)}–${formatCount(d.offset + d.actions.length)} of ${formatCount(d.total)}`}
                </span>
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
