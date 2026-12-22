/**
 * The eigenvalue spectrum at the size of the Overview: the same data, sentence, table view and
 * source line as EigenScreeChart, without the scale switch.
 */
import type { Schemas } from "../../api/client";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { lambdaThreshold, screeCaption, screeData, ScreePlot, ScreeTable } from "./scree";

export function ScreePreview({
  result,
  source,
  title = "Eigenvalues",
  height = 184,
  ...placement
}: ChartPlacement & {
  result: Schemas["RoundResult"];
  source: Provenance;
  title?: string;
  height?: number;
}) {
  const data = screeData(result.eigenvalues ?? []);
  return (
    <ChartFrame
      title={title}
      units="Eigenvalues of the client Gram matrix, largest first"
      source={source}
      caption={screeCaption(result)}
      table={<ScreeTable data={data} />}
      {...placement}
    >
      <ScreePlot
        data={data}
        threshold={lambdaThreshold(result)}
        method={result.threshold?.method}
        height={height}
        testId="scree-preview"
      />
    </ChartFrame>
  );
}
