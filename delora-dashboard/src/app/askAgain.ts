/**
 * A page can be open before its run is written, or before the firewall has judged it. What it asked
 * then was answered with "not there", and nothing asks a second time for an answer that failed. The
 * list of the run's rounds has the last word on what there is: once a newer one contradicts such an
 * answer, the question is asked again, at most once per list.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import type { Schemas } from "../api/client";
import { keys } from "../api/queries";

type Listed = Pick<Schemas["RoundSummary"], "round_id" | "result_available">;

/** Whether the list of a run's rounds says that an error about the run, or a round of it, is over. */
export function contradicts(rounds: readonly Listed[], slug: string, round: string | null) {
  switch (slug) {
    case "unknown-experiment":
      return rounds.length > 0;
    case "unknown-round":
      return rounds.some((r) => r.round_id === round);
    case "round-result-missing":
      return rounds.some((r) => r.round_id === round && r.result_available);
    case "audit-missing":
      return rounds.some((r) => r.result_available);
    default:
      return false;
  }
}

/** The round that a question about a run names (keys.round, keys.lineage and what is under them). */
function roundOf([, , what, round]: readonly unknown[]): string | null {
  return (what === "round" || what === "lineage") && typeof round === "string" ? round : null;
}

/** `listed`: when the list of rounds was read. */
export function useAskAgain(exp: string | null, rounds: readonly Listed[], listed: number): void {
  const client = useQueryClient();
  useEffect(() => {
    if (exp === null || rounds.length === 0) return;
    void client.refetchQueries({
      queryKey: keys.experiment(exp),
      type: "active",
      predicate: ({ queryKey, state: { data, error, errorUpdatedAt } }) =>
        data === undefined &&
        error !== null &&
        errorUpdatedAt < listed &&
        contradicts(rounds, error.slug, roundOf(queryKey)),
    });
  }, [client, exp, rounds, listed]);
}
