/**
 * The rules of these contracts and who holds the three roles, as the bridge read them. Most of the
 * rules are fixed for good when a contract is deployed; only the owner of the contracts can change
 * the time to appeal, the reporter and the arbiter (docs/architecture/CONTRACTS.md).
 */
import type { ReactNode } from "react";

import type { Schemas } from "../../api/client";
import { formatCount, formatSpanS, formatToken, tokenUnits } from "../../lib/format";
import { CopyableHash } from "../shared/CopyableHash";

function Pair({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border py-1.5">
      <dt className="text-ink-muted">{name}</dt>
      <dd className="shrink-0 text-right whitespace-nowrap tabular">{children}</dd>
    </div>
  );
}

export function RulesOfTheContracts({ rules }: { rules: Schemas["ChainRules"] }) {
  const roles = [
    { name: "Operator, opens and closes the rounds", address: rules.operator },
    { name: "Reporter, names the Blocked clients", address: rules.reporter },
    { name: "Arbiter, decides the appeals", address: rules.arbiter },
  ];
  return (
    <div className="mt-4 grid gap-x-10 gap-y-4 text-sm lg:grid-cols-2">
      <section aria-label="Rules">
        <h3 className="text-base font-medium">Rules</h3>
        <dl className="mt-1">
          <Pair name="Stake of a client, at least">
            {formatToken(tokenUnits(rules.minimum_stake)).text}
          </Pair>
          <Pair name="Clients in a round, at most">{formatCount(rules.max_participants)}</Pair>
          <Pair name="Time to report after the reveals">{formatSpanS(rules.report_window_s)}</Pair>
          <Pair name="Time to appeal after a report">{formatSpanS(rules.dispute_window_s)}</Pair>
          <Pair name="Time to decide an appeal">{formatSpanS(rules.appeal_window_s)}</Pair>
        </dl>
      </section>
      <section aria-label="Roles">
        <h3 className="text-base font-medium">Roles</h3>
        <dl className="mt-1">
          {roles.map(({ name, address }) => (
            <Pair key={name} name={name}>
              <CopyableHash value={address} label={`address: ${name}`} />
            </Pair>
          ))}
        </dl>
      </section>
    </div>
  );
}
