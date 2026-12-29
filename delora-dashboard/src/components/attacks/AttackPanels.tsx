/**
 * The attack monitor's side panels (P5-10): what was attempted, suspected against actual, and what
 * it cost on the chain.
 */
import type { ReactNode } from "react";

import { coordinationText, payloadInfo } from "../../lib/attribution";
import { formatToken, plural, tokenUnits } from "../../lib/format";
import { Cross } from "../chain/marks";
import { notJudged, type NoVerdicts } from "../model/lineageText";
import {
  attackLabel,
  flaggedIn,
  OUTCOMES,
  settingLabel,
  stakeRows,
  type AttackRound,
  type RunAttacks,
} from "./attackModel";

/** The attacks in the run with the settings the simulator recorded. */
export function AttackConfigList({ data }: { data: RunAttacks }) {
  if (data.attacks.length === 0) {
    return <p className="text-sm text-ink-muted">No client attacks in this run.</p>;
  }
  return (
    <div className="@container space-y-4">
      {data.attacks.map((a) => {
        const settings = Object.entries(a.settings).filter(([, v]) => v !== null);
        return (
          <section key={a.name}>
            <h3 className="text-base font-medium">{attackLabel(a.name)}</h3>
            {settings.length === 0 ? (
              <p className="text-sm text-ink-muted">The run did not record its settings.</p>
            ) : (
              <dl className="mt-1 gap-x-10 text-sm @lg:columns-2">
                {settings.map(([k, v]) => (
                  <div key={k} className="flex break-inside-avoid justify-between gap-4 py-0.5">
                    <dt className="text-ink-muted">{settingLabel(k)}</dt>
                    <dd className="text-right font-mono break-all">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </section>
        );
      })}
      {data.stake == null && (
        <p className="border-t border-border pt-3 text-xs text-ink-muted">
          This run is not settled on a chain, so no attacker could lose any stake.
        </p>
      )}
    </div>
  );
}

/** Why a round names no suspected attack. */
function whyNone(round: AttackRound, why: NoVerdicts | null): string {
  if (round.clients.length === 0) return `${notJudged(why, "round")}, so nothing was flagged.`;
  return flaggedIn(round).length > 0
    ? "This round's policy has no attribution rules, so it names no suspected attack."
    : "No client was flagged in this round.";
}

/** One round's flagged clients: the engine's suspicion next to the attack they really ran. */
export function SuspectedVersusActual({
  round,
  why,
  showTruth,
}: {
  round: AttackRound;
  /** Why the round has no verdicts, if it has none. */
  why: NoVerdicts | null;
  showTruth: boolean;
}) {
  const flagged = round.clients.filter((c) => c.attribution !== null);
  if (flagged.length === 0) return <p className="text-sm text-ink-muted">{whyNone(round, why)}</p>;
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Suspected attack of each flagged client</caption>
        <thead>
          <tr className="border-b border-border text-left text-xs text-ink-muted">
            <th scope="col" className="py-2 pr-4 font-medium">
              Client
            </th>
            <th scope="col" className="py-2 pr-4 font-medium">
              Suspected
            </th>
            {showTruth && (
              <>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Actual
                </th>
                <th scope="col" className="py-2 font-medium">
                  Result
                </th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {flagged.map((c) => {
            const outcome = c.attribution_outcome === null ? null : OUTCOMES[c.attribution_outcome];
            const Icon = outcome?.icon;
            return (
              <tr key={c.client_id} className="border-b border-border last:border-0">
                <td className="max-w-[32ch] truncate py-1.5 pr-4 font-mono" title={c.client_id}>
                  {c.client_id}
                </td>
                <td className="py-1.5 pr-4">
                  {c.attribution && (
                    <span title={payloadInfo(c.attribution).help}>
                      {payloadInfo(c.attribution).label}
                      <span className="text-ink-muted">, {coordinationText(c.attribution)}</span>
                    </span>
                  )}
                </td>
                {showTruth && (
                  <>
                    <td className="py-1.5 pr-4">
                      {c.actual === null
                        ? "—"
                        : c.actual === "honest"
                          ? "Honest"
                          : attackLabel(c.actual)}
                    </td>
                    <td className="py-1.5">
                      {outcome && Icon ? (
                        <span
                          className="inline-flex items-center gap-1 whitespace-nowrap"
                          title={outcome.help}
                        >
                          <Icon aria-hidden className="size-3.5" />
                          {outcome.label}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** What the attack cost: the stake each client lost on the chain, and where it went. */
export function SlashedStake({
  data,
  stake,
  showTruth,
  children,
}: {
  data: RunAttacks;
  stake: NonNullable<RunAttacks["stake"]>;
  showTruth: boolean;
  /** The way to the rounds on the chain. */
  children?: ReactNode;
}) {
  const rows = stakeRows(data, showTruth);
  const amount = (dlora: string) => formatToken(tokenUnits(dlora), "").text;
  const nobody = Object.keys(stake.lost).length === 0;
  return (
    <div className="space-y-3">
      {rows.length > 0 && (
        <table className="w-full text-sm">
          <caption className="sr-only">Stake that each client lost on the chain</caption>
          <thead>
            <tr className="border-b border-border text-left text-xs text-ink-muted">
              <th scope="col" className="py-2 pr-3 font-medium">
                Client
              </th>
              {showTruth && (
                <th scope="col" className="py-2 pr-3 font-medium">
                  Actual
                </th>
              )}
              <th scope="col" className="py-2 text-right font-medium">
                Lost, DLORA
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.client} className="border-b border-border last:border-0">
                <td className="py-1.5 pr-3 font-mono whitespace-nowrap">{r.client}</td>
                {showTruth && (
                  <td className="py-1.5 pr-3">
                    {r.actual === null
                      ? "—"
                      : r.actual === "honest"
                        ? "Honest"
                        : attackLabel(r.actual)}
                  </td>
                )}
                <td className="py-1.5 text-right whitespace-nowrap">
                  {r.lost === null ? (
                    <span className="text-ink-muted">kept its stake</span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 font-medium text-block tabular">
                      <svg aria-hidden width="12" height="12">
                        <g transform="translate(6 6)">
                          <Cross />
                        </g>
                      </svg>
                      {amount(r.lost)}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="text-xs text-ink-muted">
        {nobody
          ? "Nobody lost any stake: only a Blocked client is reported to the contracts."
          : `${amount(stake.burned)} burned, ${amount(stake.redistributed)} shared out among the others that showed their update.`}
        {stake.settled_rounds < stake.rounds &&
          ` ${plural(stake.rounds - stake.settled_rounds, "round")} still open.`}
      </p>
      {children !== undefined && <p className="text-sm">{children}</p>}
    </div>
  );
}
