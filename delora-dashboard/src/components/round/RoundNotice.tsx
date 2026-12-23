/**
 * What a reader must know before the verdicts of a round (N-9): that nothing but the file format
 * was checked, or that the policy only measured. In both cases every valid update is allowed, and
 * that would read as if the firewall had found nothing. Renders nothing for a round that was judged.
 */
import { CircleSlash } from "lucide-react";

import type { Schemas } from "../../api/client";
import { formatCount } from "../../lib/format";
import { scoreName } from "../../lib/scoreFields";
import { Banner } from "../shared/Banner";
import { EmptyState } from "../shared/EmptyState";
import { useRoundPolicy } from "./useRoundPolicy";

type RoundResult = Schemas["RoundResult"];

/** The Stage 1 fields of a round are null when the stage did not run. */
export function ranStage1(result: RoundResult): boolean {
  return result.stage1_ms !== null && (result.eigenvalues ?? []).length > 0;
}

/** Stage 1 compares the updates with each other, so below the policy's min_clients it does not run. */
function OnlyFormatChecked({ result }: { result: RoundResult }) {
  // A policy that was replaced is not in the catalogue: then the sentence does without its number.
  const { policy } = useRoundPolicy(result.policy_version);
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

/** The thresholds of a calibration run are infinite: it is what they are found from. */
function OnlyMeasured({ result, score }: { result: RoundResult; score: string }) {
  const flagged = (result.verdict_counts.QUARANTINE ?? 0) + (result.verdict_counts.BLOCK ?? 0);
  return (
    <Banner tone="warning" title="This round was only measured.">
      Policy {result.policy_version} sets no threshold for the {scoreName(score)}: a calibration
      finds it from scores like these.
      {flagged === 0 && " Every update that passed Stage 0 was allowed."}
    </Banner>
  );
}

export function RoundNotice({ result }: { result: RoundResult | undefined }) {
  if (result === undefined) return null;
  if (!ranStage1(result)) return <OnlyFormatChecked result={result} />;
  return result.measured_only == null ? null : (
    <OnlyMeasured result={result} score={result.measured_only} />
  );
}

/** In the place of a figure that Stage 1 would have measured. */
export function NotCompared({ what }: { what: string }) {
  return (
    <EmptyState icon={CircleSlash} message={`No ${what}: Stage 1 did not run in this round.`} />
  );
}
