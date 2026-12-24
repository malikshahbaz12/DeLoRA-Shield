/**
 * What the contracts have of a round that is shown on another page. Undefined: no bridge has seen
 * contracts, so there is nothing to say. Null: there are contracts, and this round is not on them.
 */
import { useChainRounds, useChainStatus } from "../../api/queries";
import type { LedgerRound } from "./ledger";

export type RoundOnChain = LedgerRound | "loading" | null | undefined;

export function useRoundOnChain(run: string | undefined, round: string | undefined): RoundOnChain {
  const settled = useChainStatus().data?.rules != null;
  const asked = settled && run !== undefined && round !== undefined;
  const rounds = useChainRounds(run ?? null, { enabled: asked });
  if (!asked) return undefined;
  if (rounds.data === undefined) return "loading"; // or it failed: "not deployed" would be wrong
  return rounds.data.items.find((r) => r.round_id === round) ?? null;
}
