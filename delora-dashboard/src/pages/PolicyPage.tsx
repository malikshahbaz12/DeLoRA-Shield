/**
 * Policy (I-22): the firewall policies under policies/, read-only. Which one is active, when it
 * was first used (first audit record citing its hash), its hash, and every parameter with what it
 * means. "Compare with" marks the parameters that differ from another version.
 * Policies are changed by editing the YAML files and re-running, never from the console.
 */
import { FileCode } from "lucide-react";
import { createColumnHelper } from "@tanstack/react-table";
import { useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import { usePolicies, usePolicy } from "../api/queries";
import { prov } from "../app/provenance";
import {
  changedPaths,
  flattenPolicy,
  formatParam,
  PARAM_HELP,
  type PolicyParam,
} from "../components/policy/policyParams";
import { PageHeader } from "../components/shell/PageHeader";
import { CopyableHash } from "../components/shared/CopyableHash";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { cn } from "../lib/cn";
import { formatTime } from "../lib/format";

type PolicySummary = Schemas["PolicySummary"];
const NONE = "none";

const listCol = createColumnHelper<PolicySummary>();
const listColumns = [
  listCol.accessor("version", { header: "Version", meta: { mono: true } }),
  listCol.accessor("file", { header: "File", meta: { mono: true } }),
  listCol.accessor("decision_rule", { header: "Rule", meta: { mono: true } }),
  listCol.accessor("active", {
    header: "Status",
    cell: (c) =>
      c.getValue() ? (
        <span className="font-medium text-ink">Active</span>
      ) : (
        <span className="text-ink-muted">Inactive</span>
      ),
  }),
  listCol.accessor("effective_since", {
    header: "First used",
    meta: { mono: true },
    cell: (c) => {
      const v = c.getValue();
      return v === null ? (
        <span className="text-ink-muted">Never</span>
      ) : (
        <span title={formatTime(v).utc}>{formatTime(v).local}</span>
      );
    },
  }),
];

export default function PolicyPage() {
  const policies = usePolicies();
  const [params, setParams] = useSearchParams();
  const active =
    policies.data?.items.find((p) => p.active)?.version ?? policies.data?.items[0]?.version ?? null;
  const version = params.get("version") ?? active;
  const compareTo = params.get("compare");
  const policy = usePolicy(version);
  const other = usePolicy(compareTo);
  const set = (key: string, value: string | null) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value === null || value === NONE) next.delete(key);
        else next.set(key, value);
        return next;
      },
      { replace: true },
    );
  };

  const rows: PolicyParam[] = policy.data ? flattenPolicy(policy.data.content) : [];
  const otherRows = other.data ? flattenPolicy(other.data.content) : null;
  const changed = otherRows ? changedPaths(rows, otherRows) : new Set<string>();
  const otherValue = new Map((otherRows ?? []).map((p) => [p.path, p.value]));

  const pCol = createColumnHelper<PolicyParam>();
  const paramColumns = [
    pCol.accessor("path", {
      header: "Parameter",
      cell: (c) => (
        <span className="block py-1 whitespace-normal">
          <span className="block font-mono text-sm">{c.getValue()}</span>
          {PARAM_HELP[c.getValue()] !== undefined && (
            <span className="block text-xs text-ink-muted">{PARAM_HELP[c.getValue()]}</span>
          )}
        </span>
      ),
    }),
    pCol.accessor((p) => formatParam(p.value), {
      id: "value",
      header: version ?? "Value",
      meta: { mono: true },
      cell: (c) => (
        <span className={cn(changed.has(c.row.original.path) && "font-semibold text-accent")}>
          {c.getValue()}
        </span>
      ),
    }),
    ...(otherRows
      ? [
          pCol.accessor((p) => formatParam(otherValue.get(p.path)), {
            id: "other",
            header: compareTo ?? "",
            meta: { mono: true },
            cell: (c) => (
              <span
                className={cn(
                  changed.has(c.row.original.path) ? "font-semibold" : "text-ink-muted",
                )}
              >
                {c.getValue()}
                {changed.has(c.row.original.path) && <span className="sr-only"> (differs)</span>}
              </span>
            ),
          }),
        ]
      : []),
  ];

  return (
    <>
      <PageHeader
        title="Policy"
        description="Firewall policies: thresholds and rules every verdict cites by hash. Read-only."
      />
      <QueryState
        query={policies}
        empty={(d) => d.items.length === 0}
        emptyView={
          <Panel>
            <EmptyState
              icon={FileCode}
              message="No policies found; they are YAML files under policies/."
            />
          </Panel>
        }
      >
        {(list) => (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="xl:col-span-5">
              <Panel title="Versions" bodyClassName="p-0">
                <div className="p-4 pt-2">
                  <DataTable
                    className="-mx-4"
                    label="Policy versions"
                    data={list.items}
                    columns={listColumns}
                    getRowId={(p) => p.version}
                    selectedId={version}
                    onRowActivate={(p) => {
                      set("version", p.version);
                    }}
                  />
                  <p className="mt-2 text-xs text-ink-muted">
                    Source: <span className="font-mono">{prov.policies().endpoint}</span> ·{" "}
                    {prov.policies().artifact}
                  </p>
                </div>
              </Panel>
            </div>
            <div className="xl:col-span-7">
              <Panel
                title={version !== null ? `Policy ${version}` : "Policy"}
                actions={
                  <Select
                    label="Compare with"
                    showLabel
                    mono
                    value={compareTo ?? NONE}
                    onValueChange={(v) => {
                      set("compare", v);
                    }}
                    options={[
                      { value: NONE, label: "Nothing" },
                      ...list.items
                        .filter((p) => p.version !== version)
                        .map((p) => ({ value: p.version, label: p.version })),
                    ]}
                  />
                }
              >
                <QueryState query={policy}>
                  {(p) => (
                    <div className="space-y-4">
                      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                        <div>
                          <dt className="text-ink-muted">Status</dt>
                          <dd className={p.active ? "font-medium text-ink" : ""}>
                            {p.active ? "Active: new rounds are decided with it" : "Inactive"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-ink-muted">Decision rule</dt>
                          <dd className="font-mono">{p.decision_rule}</dd>
                        </div>
                        <div>
                          <dt className="text-ink-muted">File</dt>
                          <dd className="font-mono">policies/{p.file}</dd>
                        </div>
                        <div>
                          <dt className="text-ink-muted">First used</dt>
                          <dd className="font-mono">
                            {p.effective_since === null
                              ? "Never cited by an audit record"
                              : formatTime(p.effective_since).local}
                          </dd>
                        </div>
                        <div className="sm:col-span-2">
                          <dt className="text-ink-muted">Hash (cited by every audit record)</dt>
                          <dd>
                            <CopyableHash value={p.hash} label="policy hash" />
                          </dd>
                        </div>
                      </dl>
                      {otherRows && (
                        <p className="text-sm text-ink-muted">
                          {changed.size === 0
                            ? `No differences from ${compareTo ?? ""}.`
                            : `${String(changed.size)} parameters differ from ${compareTo ?? ""}; they are shown in bold.`}
                        </p>
                      )}
                      <DataTable
                        className="-mx-4"
                        label="Policy parameters"
                        data={rows}
                        columns={paramColumns}
                        getRowId={(r) => r.path}
                        density="compact"
                      />
                      <p className="text-xs text-ink-muted">
                        Source: <span className="font-mono">{prov.policy(p.version).endpoint}</span>
                      </p>
                    </div>
                  )}
                </QueryState>
              </Panel>
            </div>
          </div>
        )}
      </QueryState>
    </>
  );
}
