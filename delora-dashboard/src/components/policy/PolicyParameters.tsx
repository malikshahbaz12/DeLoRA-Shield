/**
 * Every value of a policy with what it does, by stage; or the values of two versions side by side.
 * A value the policy's own switches leave unread is marked: it stands in the file all the same, and
 * would pass for a threshold that applies.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { Fragment } from "react";

import type { Schemas } from "../../api/client";
import { DataTable } from "../../design/primitives/DataTable";
import { cn } from "../../lib/cn";
import {
  compareParams,
  formatParam,
  idleParams,
  paramHelp,
  policyDoc,
  policyParams,
  type ComparedParam,
} from "./policyParams";
import { paramGroup } from "./policyRules";

type PolicyDetail = Schemas["PolicyDetail"];

const col = createColumnHelper<ComparedParam>();
const differs = (p: ComparedParam) => p.mine !== p.theirs;

/** A path that may break after a dot or an underscore, so that its column can get narrow. */
const breakable = (path: string) =>
  path.split(/(?<=[._])/).map((part, i) => (
    <Fragment key={i}>
      {i > 0 && <wbr />}
      {part}
    </Fragment>
  ));

function valueColumn(
  { version, content }: PolicyDetail,
  side: "mine" | "theirs",
  comparing: boolean,
) {
  const idle = idleParams(content);
  return col.accessor(side, {
    header: version,
    meta: { mono: true },
    cell: (c) => {
      const row = c.row.original;
      const value = c.getValue();
      const marked = comparing && differs(row);
      return (
        <span
          className={cn(
            "block max-w-96 whitespace-normal",
            marked && "font-semibold",
            comparing && !marked && side === "theirs" && "text-ink-muted",
          )}
        >
          {value ?? <span className="sr-only">Not in {version}</span>}
          {marked && side === "theirs" && <span className="sr-only"> (differs)</span>}
          {idle.has(row.path) && (
            <span className="block font-sans text-xs font-normal whitespace-nowrap text-ink-muted">
              not used
            </span>
          )}
        </span>
      );
    },
  });
}

export function PolicyParameters({
  policy,
  other,
  onlyDifferences,
}: {
  policy: PolicyDetail;
  /** The version to compare with. */
  other?: PolicyDetail | undefined;
  onlyDifferences: boolean;
}) {
  const comparing = other !== undefined;
  const rows: ComparedParam[] = comparing
    ? compareParams(policyDoc(policy), policyDoc(other))
    : policyParams(policy).map((p) => ({ path: p.path, mine: formatParam(p.value), theirs: null }));
  const shown = comparing && onlyDifferences ? rows.filter(differs) : rows;
  const columns = [
    col.accessor("path", {
      header: "Parameter",
      cell: (c) => {
        const help = paramHelp(c.getValue());
        // among nothing but differences, a bold name would tell nothing
        const marked = comparing && !onlyDifferences && differs(c.row.original);
        return (
          <span className="block py-1 whitespace-normal">
            <span className={cn("block font-mono text-sm", marked && "font-semibold")}>
              {breakable(c.getValue())}
            </span>
            {help !== undefined && <span className="block text-xs text-ink-muted">{help}</span>}
          </span>
        );
      },
    }),
    valueColumn(policy, "mine", comparing),
    ...(comparing ? [valueColumn(other, "theirs", comparing)] : []),
  ];
  return (
    <DataTable
      className="-mx-4"
      label="Policy parameters"
      data={shown}
      columns={columns}
      getRowId={(r) => r.path}
      groupOf={(r) => paramGroup(r.path)}
      density="compact"
    />
  );
}
