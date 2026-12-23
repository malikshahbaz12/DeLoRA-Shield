/**
 * One record of the audit log: the verdict, which scoring it belongs to beside every other scoring
 * of the client in that round, why, the scores, the hashes, and the record itself as JSON.
 * A record of the current scoring also stands on the round's ruler, between the other clients.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { Link, useLocation } from "react-router";

import { useAudit, useClients, useRound } from "../../api/queries";
import type { Schemas } from "../../api/client";
import { prov } from "../../app/provenance";
import { Drawer } from "../../design/primitives/Drawer";
import { formatNumber, formatScore, formatTime } from "../../lib/format";
import { reasonSentence } from "../../lib/reasons";
import { orderedScoreKeys, scoreField } from "../../lib/scoreFields";
import { statisticFor } from "../charts/statistic";
import { DECIDED, Score, Section } from "../clients/ClientDrawer";
import { CopyableHash } from "../shared/CopyableHash";
import { JsonBlock } from "../shared/JsonBlock";
import { QueryState } from "../shared/QueryState";
import { VerdictBadge } from "../shared/VerdictBadge";
import { keyScore, scoringHelp, scoringWord, type AuditRecord } from "./scoring";

type Page = Schemas["AuditPage"];

/** The record without what the API adds to it: its line, and which scoring it is. */
const written = (record: AuditRecord) =>
  Object.fromEntries(Object.entries(record).filter(([k]) => k !== "line" && k !== "current"));

/** The same address with another record open. */
function useLineLink() {
  const { pathname, search } = useLocation();
  return (line: number) => {
    const next = new URLSearchParams(search);
    next.set("line", String(line));
    return { pathname, search: `?${next.toString()}` };
  };
}

function Scorings({ exp, record }: { exp: string; record: AuditRecord }) {
  const all = useAudit(exp, { client_id: record.client_id, round: record.round_id });
  const to = useLineLink();
  return (
    <QueryState query={all}>
      {(d) =>
        d.total < 2 ? (
          <p className="mt-3 text-sm text-ink-muted">
            The round was scored once, so this is the client&apos;s only record.
          </p>
        ) : (
          <table className="mt-3 w-full text-sm">
            <caption className="sr-only">
              Scorings of {record.client_id} in {record.round_id}
            </caption>
            <thead>
              <tr className="border-b border-border-strong text-left text-xs text-ink-muted">
                {["Line", "Policy", "Verdict", "Key score", "Scoring"].map((h) => (
                  <th
                    key={h}
                    scope="col"
                    className={
                      h === "Key score"
                        ? "py-2 pr-3 text-right font-medium"
                        : "py-2 pr-3 font-medium"
                    }
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.items.map((r) => (
                <tr
                  key={r.line}
                  aria-current={r.line === record.line ? "true" : undefined}
                  className="border-b border-border last:border-0 hover:bg-surface-sunken aria-[current]:bg-accent-weak"
                >
                  <td className="py-1 pl-1 font-mono">
                    <Link
                      to={to(r.line)}
                      className="text-accent underline-offset-2 hover:underline"
                    >
                      {r.line}
                    </Link>
                  </td>
                  <td className="py-1 font-mono">{r.policy_version}</td>
                  <td className="py-1">
                    <VerdictBadge verdict={r.verdict} size="sm" quiet />
                  </td>
                  <td
                    className="py-1 pr-3 text-right font-mono tabular"
                    title={scoreField(keyScore(r)?.key ?? "").label}
                  >
                    {formatScore(keyScore(r)?.value)}
                  </td>
                  <td className={r.current === true ? "py-1 font-medium" : "py-1 text-ink-muted"}>
                    {scoringWord(r.current)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      }
    </QueryState>
  );
}

/**
 * The scores. The deciding one of a current record stands on the round's ruler, between the
 * threshold and the other clients; an earlier scoring has no such round to stand in.
 */
function Scores({ exp, record }: { exp: string; record: AuditRecord }) {
  const at = record.current === true ? record.round_id : null;
  const result = useRound(exp, at).data?.result;
  const items = useClients(exp, at).data?.items;
  const client = items?.find((c) => c.client_id === record.client_id);
  const lead = result && items ? statisticFor(result, items) : null;
  const key = lead?.perClient === true ? lead.key : null;
  // After another scoring, with the drawer still open, the round shows another record.
  const onRuler =
    key !== null && key in record.scores && client?.evidence_hash === record.evidence_hash;
  const others = orderedScoreKeys(record.scores).filter((k) => !onRuler || k !== key);
  return (
    <Section title="Scores">
      {onRuler && result && items && (
        <div className="mb-4">
          <Score
            name={key}
            client={client}
            round={{ result, clients: items }}
            source={prov.clients(exp, record.round_id)}
            lead
          />
        </div>
      )}
      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
        {others.map((k) => (
          <div key={k} className="contents">
            <dt>{scoreField(k).label}</dt>
            <dd className="text-right font-mono">
              {formatNumber((record.scores as Record<string, number>)[k], scoreField(k).decimals)}
            </dd>
          </div>
        ))}
      </dl>
      {Object.keys(record.scores).length === 0 && (
        <p className="text-sm text-ink-muted">No scores: the update did not reach Stage 1.</p>
      )}
    </Section>
  );
}

function RecordBody({ exp, record }: { exp: string; record: AuditRecord }) {
  const client = new URLSearchParams({
    exp,
    round: record.round_id,
    client: record.client_id,
  }).toString();
  return (
    <>
      <Section title="Verdict">
        <VerdictBadge verdict={record.verdict} />
        <p className="mt-2 text-sm text-ink-muted">
          {DECIDED[record.stage]} on {formatTime(record.timestamp).local}.
        </p>
      </Section>
      <Section title={record.current === false ? "An earlier scoring" : "Scoring"}>
        <p className="text-sm text-ink-muted">{scoringHelp(record.current)}</p>
        <Scorings exp={exp} record={record} />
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
      <Scores exp={exp} record={record} />
      <Section title="Evidence">
        <dl className="space-y-1 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Evidence hash</dt>
            <dd>
              <CopyableHash value={record.evidence_hash} label="evidence hash" />
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Policy {record.policy_version}</dt>
            <dd>
              <CopyableHash value={record.policy_hash} label="policy hash" />
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-ink-muted">Run</dt>
            <dd className="font-mono break-all">{record.run_tag ?? "—"}</dd>
          </div>
        </dl>
        <Link
          to={{ pathname: "/clients", search: `?${client}` }}
          className="mt-3 inline-block text-sm text-accent underline-offset-2 hover:underline"
        >
          {record.client_id} on the Clients page
        </Link>
      </Section>
      <Section title="Engine details">
        <pre className="max-h-64 overflow-auto rounded-sm bg-surface-sunken p-3 font-mono text-xs">
          {JSON.stringify(record.extra, null, 2)}
        </pre>
      </Section>
      <section className="border-t border-border py-4">
        <JsonBlock
          title="Record as JSON"
          value={written(record)}
          copyLabel="Copy record"
          testId="record-json"
        />
      </section>
    </>
  );
}

/** The record on line `line`: from the page on screen, or asked for on its own. */
export function RecordDrawer({
  exp,
  line,
  log,
  record,
  query,
  onClose,
}: {
  exp: string;
  line: number | null;
  log: string;
  record: AuditRecord | undefined;
  /** Where the record comes from when it is not on the page. */
  query: UseQueryResult<Page>;
  onClose: () => void;
}) {
  return (
    <Drawer
      open={line !== null}
      onOpenChange={(o) => {
        if (!o) onClose();
      }}
      title={<span className="font-mono">{`${log}:${String(line)}`}</span>}
      description={record ? `${record.client_id} in ${record.round_id}` : undefined}
    >
      {record ? (
        <RecordBody exp={exp} record={record} />
      ) : (
        <QueryState query={query}>
          {() => (
            <p className="text-base text-ink-muted">
              This run has no record on line {line} of the log.
            </p>
          )}
        </QueryState>
      )}
    </Drawer>
  );
}
