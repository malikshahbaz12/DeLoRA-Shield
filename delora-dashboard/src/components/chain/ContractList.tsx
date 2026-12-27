/**
 * The contracts of the project and what each of them does. With a chain also the address of each
 * and whether there is code at it; an address that is not configured is said to be missing, never
 * drawn as if it were empty.
 */
import { CircleCheck, CircleX } from "lucide-react";
import type { ReactNode } from "react";

import { CopyableHash } from "../shared/CopyableHash";
import type { ChainStatus } from "./readChain";

const CONTRACTS = [
  {
    name: "RoundCoordinator",
    does: "Opens the rounds, takes the hashes and the reveals, and keeps the deadlines.",
  },
  {
    name: "SlashingEngine",
    does: "Takes the report on a round, hears the appeals and carries out the slash.",
  },
  {
    name: "StakingVault",
    does: "Holds the stake, locks it while a round is open and splits a slashed one.",
  },
  {
    name: "RoundSeals",
    does: "Keeps the hash of every round's verdicts, so that a later change shows.",
  },
  { name: "DeLoRAToken", does: "The token that clients stake, DLORA." },
] as const;
/** Contracts from before ADR-028 work without it: that is no gap in the settings. */
const LATER = "RoundSeals";

function Deployed({ has, simulated }: { has: boolean | undefined; simulated: boolean }) {
  if (has === undefined) {
    return <span className="text-ink-muted">{simulated ? "Not on any chain" : "Not checked"}</span>;
  }
  return has ? (
    <span className="inline-flex items-center gap-1 text-allow">
      <CircleCheck aria-hidden className="size-4" />
      Code deployed
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-block">
      <CircleX aria-hidden className="size-4" />
      No code at this address
    </span>
  );
}

export function ContractList({
  status,
  code,
}: {
  /** The API's configuration; without it only what the contracts do is listed. */
  status?: ChainStatus;
  /** Whether there is code, by configured name; undefined until the chain has answered. */
  code?: Record<string, boolean> | undefined;
}) {
  const configured = Object.entries(status?.contracts ?? {});
  const entryOf = (name: string) =>
    configured.find(([key]) => key.toLowerCase() === name.toLowerCase());
  const others = configured.filter(
    ([key]) => !CONTRACTS.some((c) => c.name.toLowerCase() === key.toLowerCase()),
  );
  const rows = [
    ...CONTRACTS.map((c) => ({ ...c, entry: entryOf(c.name) })),
    ...others.map((entry) => ({
      name: entry[0],
      does: "Another address in the API's settings.",
      entry,
    })),
  ];
  const place = (name: string, entry: [string, string] | undefined): ReactNode => {
    if (status === undefined) return null;
    if (entry === undefined) {
      const known = name === LATER && configured.length > 0;
      return (
        <span className="text-ink-muted">
          {known ? "Not part of these contracts" : "No address configured"}
        </span>
      );
    }
    const [key, address] = entry;
    return (
      <>
        <CopyableHash value={address} label={`${name} address`} />
        <Deployed has={code?.[key]} simulated={status.simulated} />
        {status.explorer_url !== null && (
          <a
            href={`${status.explorer_url}/address/${address}`}
            target="_blank"
            rel="noreferrer"
            aria-label={`Explorer: ${name}`}
          >
            Explorer
          </a>
        )}
      </>
    );
  };
  return (
    <div className="@container">
      <ul aria-label="Contracts" className="divide-y divide-border text-base">
        {rows.map(({ name, does, entry }) => (
          <li
            key={name}
            className="grid gap-x-6 gap-y-0.5 py-2 @2xl:grid-cols-[144px_minmax(0,1fr)_auto] @2xl:items-baseline"
          >
            <span className="font-medium">{name}</span>
            <span className="text-ink-muted">{does}</span>
            {status !== undefined && (
              <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                {place(name, entry)}
              </span>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-ink-muted">
        The contracts are tested but not audited, and the token has no value.
      </p>
    </div>
  );
}
