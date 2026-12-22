/**
 * VerdictLog (P5-11, FR-12): the round's verdicts as short log lines, flagged clients first, each
 * with the reason in plain words. The full hash-chained record is the Audit log page.
 */
import type { ClientRow } from "../../api/client";
import { reasonSentence } from "../../lib/reasons";
import { VERDICT_ORDER } from "../../lib/verdicts";
import { VerdictBadge } from "../shared/VerdictBadge";

export function logOrder(clients: readonly ClientRow[]): ClientRow[] {
  // ALLOW is first in VERDICT_ORDER; the log starts with what was excluded.
  const rank = (c: ClientRow) => (c.verdict === "ALLOW" ? VERDICT_ORDER.length : 0);
  return [...clients].sort((a, b) => rank(a) - rank(b) || a.client_id.localeCompare(b.client_id));
}

export function VerdictLog({
  clients,
  onSelect,
}: {
  clients: readonly ClientRow[];
  onSelect: (clientId: string) => void;
}) {
  return (
    <ul aria-label="Verdict log" className="divide-y divide-border">
      {logOrder(clients).map((c) => {
        const reason = c.stage0.rules[0] ?? c.reasons[0];
        return (
          <li key={c.client_id} className="flex items-start gap-3 py-2 text-sm">
            <button
              type="button"
              className="shrink-0 rounded-sm font-mono text-accent hover:underline"
              onClick={() => {
                onSelect(c.client_id);
              }}
            >
              {c.client_id}
            </button>
            <VerdictBadge verdict={c.verdict} size="sm" />
            <span className="min-w-0 text-ink-muted">
              {reason === undefined ? "No rule fired." : reasonSentence(reason)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
