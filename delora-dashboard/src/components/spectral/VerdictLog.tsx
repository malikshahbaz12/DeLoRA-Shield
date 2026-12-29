/**
 * VerdictLog (P5-11, FR-12): the round's verdicts as short log lines, excluded clients first, each
 * with the reason in plain words and, when one score decides, that score under the round's
 * threshold. Clients that no rule touched need no line of their own: they stand together at the
 * end. The full records are on the Audit log page.
 */
import type { ClientRow } from "../../api/client";
import { cn } from "../../lib/cn";
import { reasonSentence } from "../../lib/reasons";
import { VERDICT_ORDER } from "../../lib/verdicts";
import { ScoreCell } from "../charts/ScoreScale";
import type { LeadScore } from "../charts/statistic";
import { VerdictBadge } from "../shared/VerdictBadge";

export function logOrder(clients: readonly ClientRow[]): ClientRow[] {
  // ALLOW is first in VERDICT_ORDER; the log starts with what was excluded.
  const rank = (c: ClientRow) => (c.verdict === "ALLOW" ? VERDICT_ORDER.length : 0);
  return [...clients].sort((a, b) => rank(a) - rank(b) || a.client_id.localeCompare(b.client_id));
}

const ruleOf = (c: ClientRow): string | undefined => c.stage0.rules[0] ?? c.reasons[0];
const untouched = (c: ClientRow) => c.verdict === "ALLOW" && ruleOf(c) === undefined;

export function VerdictLog({
  clients,
  lead = null,
  onSelect,
}: {
  clients: readonly ClientRow[];
  /** The one score that decides a client in this round, if there is one. */
  lead?: LeadScore | null;
  onSelect: (clientId: string) => void;
}) {
  const order = logOrder(clients);
  const lines = order.filter((c) => !untouched(c)).length;
  return (
    <div className="@container">
      <ul
        aria-label="Verdict log"
        className="grid grid-cols-1 gap-x-6 text-sm @sm:grid-cols-2 @3xl:grid-cols-4 @5xl:grid-cols-5"
      >
        {order.map((c, i) => {
          const rule = ruleOf(c);
          const score =
            lead === null ? undefined : (c.scores as Record<string, number | undefined>)[lead.key];
          const id = (
            <button
              type="button"
              title={c.client_id}
              className="max-w-full min-w-0 justify-self-start truncate rounded-sm font-mono text-accent hover:underline"
              onClick={() => {
                onSelect(c.client_id);
              }}
            >
              {c.client_id}
            </button>
          );
          if (untouched(c))
            return (
              <li key={c.client_id} className="flex items-center gap-4 py-1">
                {id}
                <VerdictBadge verdict={c.verdict} size="sm" quiet />
              </li>
            );
          return (
            <li
              key={c.client_id}
              className={cn(
                "col-span-full grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-4 gap-y-0.5 border-b border-border py-1.5",
                "@2xl:grid-cols-[fit-content(16rem)_7.5rem_minmax(0,1fr)_11rem]",
                i === lines - 1 && lines < order.length && "mb-2",
              )}
            >
              {id}
              <VerdictBadge verdict={c.verdict} size="sm" quiet />
              {/* In a narrow panel the reason stands under the client and its verdict. */}
              <span className="col-span-full @2xl:col-span-1">
                {rule === undefined ? "No rule fired." : reasonSentence(rule)}
              </span>
              <span className="col-span-full text-right @2xl:col-span-1">
                {lead !== null && score !== undefined && (
                  <ScoreCell
                    wide
                    value={score}
                    threshold={lead.threshold}
                    max={lead.max}
                    verdict={c.verdict}
                  />
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
