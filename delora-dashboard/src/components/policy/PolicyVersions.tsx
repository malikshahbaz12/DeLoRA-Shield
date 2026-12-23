/**
 * The policy files, newest first, and after them the policy of synthetic rounds, which is not one
 * of them. Under the status stands what a version does not do: measure only, or judge only
 * generated rounds.
 */
import { createColumnHelper } from "@tanstack/react-table";

import type { Schemas } from "../../api/client";
import { DataTable } from "../../design/primitives/DataTable";
import { cn } from "../../lib/cn";
import { formatDate, formatTime } from "../../lib/format";

type PolicySummary = Schemas["PolicySummary"];

function Status({ policy: p }: { policy: PolicySummary }) {
  const word = p.synthetic ? "Synthetic" : p.active ? "Active" : "Inactive";
  const limit = p.synthetic ? "rounds only" : p.can_quarantine ? null : "measures only";
  return (
    <span className={cn("block py-1", p.active ? "font-medium text-ink" : "text-ink-muted")}>
      {word}
      {limit !== null && <span className="block text-xs font-normal text-ink-muted">{limit}</span>}
    </span>
  );
}

const col = createColumnHelper<PolicySummary>();
const columns = [
  col.accessor("version", {
    header: "Version",
    cell: (c) => (
      <span className="block py-1.5 font-mono text-sm">
        {c.getValue()}
        <span className="block text-xs text-ink-muted max-sm:hidden">{c.row.original.file}</span>
      </span>
    ),
  }),
  col.accessor("decision_rule", { header: "Rule", meta: { mono: true, notOnPhone: true } }),
  col.accessor("active", {
    header: "Status",
    cell: (c) => <Status policy={c.row.original} />,
  }),
  col.accessor("effective_since", {
    header: "First used",
    cell: (c) => {
      const v = c.getValue();
      return v === null ? (
        <span className="text-ink-muted">Never</span>
      ) : (
        <span title={`${formatTime(v).local} (${formatTime(v).utc})`}>{formatDate(v)}</span>
      );
    },
  }),
];

export function PolicyVersions({
  policies,
  selected,
  onSelect,
}: {
  policies: readonly PolicySummary[];
  selected: string | null;
  onSelect: (version: string) => void;
}) {
  return (
    <DataTable
      className="-mx-4"
      label="Policy versions"
      data={policies}
      columns={columns}
      getRowId={(p) => p.version}
      selectedId={selected}
      onRowActivate={(p) => {
        onSelect(p.version);
      }}
    />
  );
}
