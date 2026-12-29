/**
 * The columns of the audit log. Their ids and headings are those of the export (IF-API-23), so a
 * file has the columns on screen, in the same order and under the same names. The time and the hash
 * are muted: they are looked up, while the client, the verdict and the reason are read.
 */
import { createColumnHelper } from "@tanstack/react-table";

import { formatCount, formatHash, formatScore, formatTime, lineNumber } from "../../lib/format";
import { isDiagnostic, reasonLabel } from "../../lib/reasons";
import { scoreField } from "../../lib/scoreFields";
import { VerdictBadge } from "../shared/VerdictBadge";
import { keyScore, Scoring, scoringWord, shortTag, type AuditRecord } from "./scoring";

const col = createColumnHelper<AuditRecord>();

export function auditColumns(variant: string | null | undefined) {
  return [
    col.accessor((r) => lineNumber(r.line), {
      id: "line",
      header: "Line",
      meta: { numeric: true },
    }),
    col.accessor("timestamp", {
      id: "timestamp",
      header: "Time",
      meta: { className: "tabular" },
      cell: (c) => (
        <span className="text-ink-muted" title={formatTime(c.getValue()).utc}>
          {formatTime(c.getValue()).local}
        </span>
      ),
    }),
    col.accessor("round_id", { id: "round_id", header: "Round", meta: { mono: true } }),
    col.accessor("client_id", {
      id: "client_id",
      header: "Client",
      meta: { mono: true, name: true },
    }),
    col.accessor("verdict", {
      id: "verdict",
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
          <span data-reasons title={row.original.reasons.join("\n")}>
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
    col.accessor("policy_version", {
      id: "policy_version",
      header: "Policy",
      meta: { mono: true },
    }),
    col.accessor((r) => scoringWord(r.current), {
      id: "scoring",
      header: "Scoring",
      cell: ({ row }) => <Scoring current={row.original.current} />,
    }),
    col.accessor("evidence_hash", {
      id: "evidence_hash",
      header: "Evidence",
      meta: { mono: true },
      enableSorting: false,
      cell: (c) => (
        <span className="text-ink-muted" title={c.getValue()}>
          {formatHash(c.getValue())}
        </span>
      ),
    }),
    col.accessor("run_tag", {
      id: "run_tag",
      header: "Run",
      meta: { mono: true },
      cell: (c) => (
        <span className="text-xs text-ink-muted" title={c.getValue() ?? undefined}>
          {shortTag(c.getValue(), variant)}
        </span>
      ),
    }),
  ];
}
