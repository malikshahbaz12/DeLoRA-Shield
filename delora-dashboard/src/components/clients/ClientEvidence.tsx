/**
 * Client evidence shown under the client details in the drawer (I-20): the client's verdict in
 * every round of the experiment (/clients/{id}/history), as marks and as a table, and its audit
 * records for this round (/audit?client_id=&round=): the current one, and folded away those of
 * earlier scorings. Each list states the endpoint it came from.
 */
import { ChevronRight, History, ScrollText } from "lucide-react";
import { Link } from "react-router";

import type { Schemas } from "../../api/client";
import { useAudit, useClientHistory } from "../../api/queries";
import { prov } from "../../app/provenance";
import { useLinkWith } from "../../app/useLinkWith";
import { formatHash, formatScore, formatTime, lineNumber } from "../../lib/format";
import { reasonCode } from "../../lib/reasons";
import { scoreField } from "../../lib/scoreFields";
import { HistoryTrace, historyScore } from "../charts/HistoryTrace";
import { EmptyState } from "../shared/EmptyState";
import { QueryState } from "../shared/QueryState";
import { SourceLine } from "../shared/SourceLine";
import { VerdictBadge } from "../shared/VerdictBadge";
import { Section } from "./ClientDrawer";

export function ClientHistory({
  exp,
  clientId,
  currentRound,
}: {
  exp: string;
  clientId: string;
  currentRound: string | null;
}) {
  const history = useClientHistory(exp, clientId);
  const linkWith = useLinkWith();
  return (
    <Section title="History">
      <QueryState
        query={history}
        empty={(d) => d.items.length === 0}
        emptyView={<EmptyState icon={History} message="This client has no earlier rounds." />}
      >
        {(d) => (
          <>
            {d.items.length > 1 && <HistoryTrace rounds={d.items} currentRound={currentRound} />}
            <table className="w-full text-sm">
              <caption className="sr-only">Verdict of {clientId} in each round</caption>
              <thead>
                <tr className="border-b border-border-strong text-ink-muted">
                  <th scope="col" className="py-2 pr-3 text-left text-xs font-medium">
                    Round
                  </th>
                  <th scope="col" className="py-2 pr-3 text-left text-xs font-medium">
                    Verdict
                  </th>
                  <th scope="col" className="py-2 text-right text-xs font-medium">
                    Statistic
                  </th>
                  <th scope="col" className="py-2 text-right text-xs font-medium">
                    Threshold
                  </th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((h) => {
                  const stat = h.threshold_statistic ?? null;
                  return (
                    <tr
                      key={h.round_id}
                      // the round on screen stands out by weight
                      className="border-b border-border last:border-0 hover:bg-surface-sunken aria-[current]:font-semibold"
                      aria-current={h.round_id === currentRound ? "true" : undefined}
                    >
                      <td className="py-1.5 font-mono">
                        {h.round_id === currentRound ? (
                          h.round_id
                        ) : (
                          <Link
                            to={linkWith({ round: h.round_id })}
                            className="text-accent underline-offset-2 hover:underline"
                          >
                            {h.round_id}
                          </Link>
                        )}
                      </td>
                      <td className="py-1.5">
                        <VerdictBadge verdict={h.verdict} size="sm" />
                      </td>
                      <td
                        className="py-1.5 text-right font-mono"
                        title={stat === null ? undefined : scoreField(stat).label}
                      >
                        {formatScore(historyScore(h))}
                      </td>
                      <td className="py-1.5 text-right font-mono">{formatScore(h.threshold)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </>
        )}
      </QueryState>
      <SourceLine source={prov.history(exp, clientId)} className="mt-2" />
    </Section>
  );
}

type Page = Schemas["AuditPage"];

function RecordList({ page, records }: { page: Page; records: Page["items"] }) {
  return (
    <ul className="divide-y divide-border text-sm">
      {records.map((a) => {
        const at = new URLSearchParams({
          exp: page.experiment_id,
          round: a.round_id,
          line: String(a.line),
        });
        return (
          <li key={a.line} className="py-3 first:pt-0">
            <div className="flex items-center justify-between gap-2">
              <VerdictBadge verdict={a.verdict} size="sm" />
              <span className="tabular text-xs text-ink-muted" title={formatTime(a.timestamp).utc}>
                {formatTime(a.timestamp).local}
              </span>
            </div>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 font-mono text-xs">
              <dt className="font-sans text-ink-muted">Line</dt>
              <dd>
                <Link
                  to={{ pathname: "/audit", search: `?${at.toString()}` }}
                  className="text-accent underline-offset-2 hover:underline"
                >
                  {page.audit_log}:{lineNumber(a.line)}
                </Link>
              </dd>
              <dt className="font-sans text-ink-muted">Run</dt>
              <dd className="break-all">{a.run_tag ?? "—"}</dd>
              <dt className="font-sans text-ink-muted">Policy</dt>
              <dd>{a.policy_version}</dd>
              <dt className="font-sans text-ink-muted">Evidence</dt>
              <dd title={a.evidence_hash}>{formatHash(a.evidence_hash)}</dd>
              <dt className="font-sans text-ink-muted">Reasons</dt>
              <dd>{a.reasons.length === 0 ? "—" : a.reasons.map(reasonCode).join(", ")}</dd>
            </dl>
          </li>
        );
      })}
    </ul>
  );
}

export function ClientAuditRecords({
  exp,
  clientId,
  round,
}: {
  exp: string;
  clientId: string;
  round: string;
}) {
  const audit = useAudit(exp, { client_id: clientId, round });
  return (
    <Section title="Audit records">
      <QueryState
        query={audit}
        empty={(d) => d.items.length === 0}
        emptyView={
          <EmptyState icon={ScrollText} message="No audit records for this client in this round." />
        }
      >
        {(d) => {
          const earlier = d.items.filter((a) => a.current === false);
          return (
            <>
              <RecordList page={d} records={d.items.filter((a) => a.current !== false)} />
              {earlier.length > 0 && (
                <details className="group/earlier">
                  <summary className="-mx-1 flex h-8 cursor-pointer list-none items-center gap-1 rounded-sm px-1 text-sm hover:bg-surface-sunken [&::-webkit-details-marker]:hidden">
                    <ChevronRight
                      aria-hidden
                      className="size-4 text-ink-muted transition-transform group-open/earlier:rotate-90 motion-reduce:transition-none"
                    />
                    <span>
                      {earlier.length === 1
                        ? "1 earlier scoring"
                        : `${String(earlier.length)} earlier scorings`}
                    </span>
                  </summary>
                  <div className="pt-2">
                    <RecordList page={d} records={earlier} />
                  </div>
                </details>
              )}
            </>
          );
        }}
      </QueryState>
      <SourceLine
        source={{
          ...prov.audit(exp),
          endpoint: `${prov.audit(exp).endpoint}?client_id=${clientId}&round=${round}`,
        }}
        className="mt-2"
      />
    </Section>
  );
}

export function ClientEvidence({
  exp,
  clientId,
  round,
}: {
  exp: string | null;
  clientId: string | null;
  round: string | null;
}) {
  if (exp === null || clientId === null) return null;
  return (
    <>
      <ClientHistory exp={exp} clientId={clientId} currentRound={round} />
      {round !== null && <ClientAuditRecords exp={exp} clientId={clientId} round={round} />}
    </>
  );
}
