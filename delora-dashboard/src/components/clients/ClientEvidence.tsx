/**
 * Client evidence shown under the client details in the drawer (I-20): the client's verdict in
 * every round of the experiment (/clients/{id}/history) and its audit records for this round
 * (/audit?client_id=&round=). Each list states the endpoint it came from.
 */
import { History, ScrollText } from "lucide-react";
import { useAudit, useClientHistory } from "../../api/queries";
import { prov } from "../../app/provenance";
import { formatHash, formatScore, formatTime } from "../../lib/format";
import { reasonCode } from "../../lib/reasons";
import { scoreField } from "../../lib/scoreFields";
import { EmptyState } from "../shared/EmptyState";
import { QueryState } from "../shared/QueryState";
import { VerdictBadge } from "../shared/VerdictBadge";
import { Section } from "./ClientDrawer";

function SourceLine({ endpoint }: { endpoint: string }) {
  return (
    <p className="mt-1 text-xs text-ink-muted">
      Source: <span className="font-mono break-all">{endpoint}</span>
    </p>
  );
}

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
  return (
    <Section title="History">
      <QueryState
        query={history}
        empty={(d) => d.items.length === 0}
        emptyView={<EmptyState icon={History} message="This client has no earlier rounds." />}
      >
        {(d) => (
          <table className="w-full text-sm">
            <caption className="sr-only">Verdict of {clientId} in each round</caption>
            <thead>
              <tr className="border-b border-border text-ink-muted">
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
                const value =
                  stat === null
                    ? undefined
                    : (h.scores as Record<string, number | undefined>)[stat];
                return (
                  <tr
                    key={h.round_id}
                    className="border-b border-border last:border-0 hover:bg-surface-sunken"
                    aria-current={h.round_id === currentRound ? "true" : undefined}
                  >
                    <td className="py-1.5 font-mono">
                      {h.round_id}
                      {h.round_id === currentRound ? " ·" : ""}
                    </td>
                    <td className="py-1.5">
                      <VerdictBadge verdict={h.verdict} size="sm" />
                    </td>
                    <td
                      className="py-1.5 text-right font-mono"
                      title={stat === null ? undefined : scoreField(stat).label}
                    >
                      {formatScore(value)}
                    </td>
                    <td className="py-1.5 text-right font-mono">{formatScore(h.threshold)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </QueryState>
      <SourceLine endpoint={prov.history(exp, clientId).endpoint} />
    </Section>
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
        {(d) => (
          <ul className="space-y-2 text-sm">
            {d.items.map((a) => (
              <li key={a.line} className="rounded-sm border border-border p-2">
                <div className="flex items-center justify-between gap-2">
                  <VerdictBadge verdict={a.verdict} size="sm" />
                  <span
                    className="font-mono text-xs text-ink-muted"
                    title={formatTime(a.timestamp).utc}
                  >
                    {formatTime(a.timestamp).local}
                  </span>
                </div>
                <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 font-mono text-xs">
                  <dt className="font-sans text-ink-muted">Line</dt>
                  <dd>
                    {d.audit_log}:{a.line}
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
            ))}
          </ul>
        )}
      </QueryState>
      <SourceLine endpoint={`${prov.audit(exp).endpoint}?client_id=${clientId}&round=${round}`} />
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
