/**
 * What the contracts have of a round that is shown on another page. Undefined: no bridge has seen
 * contracts, so there is nothing to say. Null: there are contracts, and nobody attached this run.
 * An attached run whose round is not on them yet has a reason: its turn has not come, or it is older
 * than the first round that the bridge settles of this run.
 */
import { useChainRounds, useChainStatus } from "../../api/queries";
import type { LedgerRound } from "./ledger";

/** `from`: the first round of the run that is settled, when this one comes before it. */
export interface NotYetOnChain {
  waits: true;
  from: string | null;
}
export type RoundOnChain = LedgerRound | NotYetOnChain | "loading" | null | undefined;

export function useRoundOnChain(run: string | undefined, round: string | undefined): RoundOnChain {
  const settled = useChainStatus().data?.rules != null;
  const asked = settled && run !== undefined && round !== undefined;
  const rounds = useChainRounds(run ?? null, { enabled: asked });
  if (!asked) return undefined;
  if (rounds.data === undefined) return "loading"; // or it failed: "not deployed" would be wrong
  const found = rounds.data.items.find((r) => r.round_id === round);
  if (found !== undefined) return found;
  const attached = rounds.data.runs.find((r) => r.run_id === run);
  if (attached === undefined) return null;
  const from = attached.first_round;
  return { waits: true, from: from !== null && round < from ? from : null };
}
