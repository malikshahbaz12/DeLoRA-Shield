/**
 * Per-client decision statistic (I-19), drawn as a round trace. When the engine's recorded
 * threshold is on a per-client score (decision rule v2: projected_peer) the trace shows that score
 * with the threshold across it. When the threshold is a round statistic (v1: spectral_ratio) it
 * shows the per-client spectral score with no line, and the sentence below says why.
 */
import type { ClientRow, Schemas } from "../../api/client";
import { RoundTrace } from "../charts/RoundTrace";
import type { ChartPlacement } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";

export { statisticData, statisticFor, type StatDatum } from "../charts/statistic";

export function ClientStatisticChart({
  result,
  clients,
  source,
  onSelect,
  selectedId = null,
  ...placement
}: ChartPlacement & {
  result: Schemas["RoundResult"];
  clients: readonly ClientRow[];
  source: Provenance;
  onSelect: (id: string) => void;
  selectedId?: string | null;
}) {
  return (
    <div data-testid="statistic-chart">
      <RoundTrace
        result={result}
        clients={clients}
        source={source}
        onSelect={onSelect}
        selectedId={selectedId}
        {...placement}
      />
    </div>
  );
}
