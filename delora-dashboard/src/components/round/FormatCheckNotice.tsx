/**
 * Says that nothing but the file format was checked in this round (N-9). Stage 1 compares the
 * updates with each other, so below the policy's min_clients it does not run, and every update that
 * passed Stage 0 is allowed. Renders nothing for a round Stage 1 judged.
 */
import { CircleSlash } from "lucide-react";

import type { Schemas } from "../../api/client";
import { formatCount } from "../../lib/format";
import { Banner } from "../shared/Banner";
import { EmptyState } from "../shared/EmptyState";
import { useRoundPolicy } from "./useRoundPolicy";

type RoundResult = Schemas["RoundResult"];

/** The Stage 1 fields of a round are null when the stage did not run. */
export function ranStage1(result: RoundResult): boolean {
  return result.stage1_ms !== null && (result.eigenvalues ?? []).length > 0;
}

export function FormatCheckNotice({ result }: { result: RoundResult | undefined }) {
  const skipped = result !== undefined && !ranStage1(result);
  // The policy of a fast preview is not in the catalogue: then the sentence does without its number.
  const { policy } = useRoundPolicy(skipped ? result.policy_version : null);
  if (!skipped) return null;
  const rules = policy.data?.content.stage1 as
    { enabled?: unknown; min_clients?: unknown } | undefined;
  const passed = formatCount(result.n_clients - (result.verdict_counts.REJECT ?? 0));
  return (
    <Banner tone="warning" title="This round was only format-checked.">
      {rules?.enabled === false
        ? "Its policy switches Stage 1 off."
        : typeof rules?.min_clients === "number"
          ? `Stage 1 compares the updates with each other and needs at least ${formatCount(rules.min_clients)}; ${passed} passed Stage 0.`
          : `Stage 1 compares the updates with each other, and ${passed} updates are too few.`}{" "}
      Every update that passed Stage 0 was allowed.
    </Banner>
  );
}

/** In the place of a figure that Stage 1 would have measured. */
export function NotCompared({ what }: { what: string }) {
  return (
    <EmptyState icon={CircleSlash} message={`No ${what}: Stage 1 did not run in this round.`} />
  );
}
