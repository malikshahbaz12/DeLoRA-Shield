/**
 * Per-client decision statistic (I-19), drawn as a round trace. When the engine's recorded
 * threshold is on a per-client score (decision rule v2: projected_peer) the trace shows that score
 * with the threshold across it. When the threshold is a round statistic (v1: spectral_ratio) it
 * shows the per-client spectral score with no line, and the sentence below says why.
 */
import { RoundTrace, type RoundTraceProps } from "../charts/RoundTrace";

export { statisticData, statisticFor, type StatDatum } from "../charts/statistic";

export function ClientStatisticChart(props: Omit<RoundTraceProps, "title">) {
  return (
    <div data-testid="statistic-chart">
      <RoundTrace {...props} />
    </div>
  );
}
