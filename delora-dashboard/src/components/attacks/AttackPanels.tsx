/** The attack monitor's side panels (P5-10): what was attempted, and suspected against actual. */
import { MILESTONES } from "../../lib/milestones";
import { coordinationText, payloadInfo } from "../../lib/attribution";
import {
  attackLabel,
  flaggedIn,
  OUTCOMES,
  settingLabel,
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
      <p className="border-t border-border pt-3 text-xs text-ink-muted">
        Slashed stake per attacker arrives with the bridge in {MILESTONES.bridge.milestone}.
      </p>
    </div>
  );
}

/** Why a round names no suspected attack. */
function whyNone(round: AttackRound): string {
  if (round.clients.length === 0) return "No firewall judged this round, so nothing was flagged.";
  return flaggedIn(round).length > 0
    ? "This round's policy has no attribution rules, so it names no suspected attack."
    : "No client was flagged in this round.";
}

/** One round's flagged clients: the engine's suspicion next to the attack they really ran. */
export function SuspectedVersusActual({
  round,
  showTruth,
}: {
  round: AttackRound;
  showTruth: boolean;
}) {
  const flagged = round.clients.filter((c) => c.attribution !== null);
  if (flagged.length === 0) return <p className="text-sm text-ink-muted">{whyNone(round)}</p>;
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
                <td className="py-1.5 pr-4 font-mono">{c.client_id}</td>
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
