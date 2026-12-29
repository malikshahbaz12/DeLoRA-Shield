/** Why a round has no verdicts, for a page that shows it among others; null while that is not known. */
import { useLineage } from "../api/queries";
import { whyNoVerdicts, type NoVerdicts } from "../components/model/lineageText";

export function useWhyNoVerdicts(
  exp: string,
  round: string | null | undefined,
): { why: NoVerdicts | null; lineage: ReturnType<typeof useLineage>["data"] } {
  const { data } = useLineage(exp, round);
  // Of another round of the run, while this one's answer is on its way.
  const lineage = data?.round_id === round ? data : undefined;
  return { why: lineage === undefined ? null : whyNoVerdicts(lineage), lineage };
}
