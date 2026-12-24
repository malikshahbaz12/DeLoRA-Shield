/**
 * Eigenvalue spectrum (I-19): bars for lambda_1..lambda_n in descending order, with the first one's
 * share of the total and a linear or logarithmic scale. A dashed threshold line is drawn only when
 * the engine's threshold is on the spectral ratio (decision rule v1): lambda_1 > tau * sum(lambda)
 * is exactly the engine's test. For v2 the threshold applies per client (projected peer score), so
 * no line is drawn on this axis and the sentence below says so.
 */
import { useState } from "react";

import type { Schemas } from "../../api/client";
import { SegmentedControl } from "../../design/primitives/SegmentedControl";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";
import {
  lambdaThreshold,
  screeCaption,
  screeData,
  ScreePlot,
  ScreeTable,
  type ScreeDatum,
} from "./scree";

export { lambdaThreshold, screeCaption, screeData, ScreeTable, type ScreeDatum };

type RoundResult = Schemas["RoundResult"];

export interface EigenScreeChartProps extends ChartPlacement {
  result: RoundResult;
  source: Provenance;
  compact?: boolean;
  title?: string;
  height?: number;
  sentence?: boolean;
}

const UNITS = "Eigenvalues of the client Gram matrix, largest first";

export function EigenScreeChart({
  result,
  source,
  compact = false,
  title = "Eigenvalue spectrum",
  height = compact ? 184 : 280,
  sentence = true,
  ...placement
}: EigenScreeChartProps) {
  const [scale, setScale] = useState<"linear" | "log">("linear");
  const log = scale === "log";
  const data = screeData(result.eigenvalues ?? []);
  // Log scale cannot show zero or negative eigenvalues (numerical zeros): they are omitted there.
  const plotted = log ? data.filter((d) => d.value > 0) : data;
  return (
    <ChartFrame
      title={title}
      units={UNITS}
      source={source}
      caption={sentence ? screeCaption(result) : undefined}
      table={<ScreeTable data={data} />}
      {...placement}
      actions={
        compact ? undefined : (
          <SegmentedControl
            label="Scale"
            value={scale}
            onChange={setScale}
            segments={[
              { value: "linear", label: "Linear", name: "Linear scale" },
              { value: "log", label: "Log", name: "Log scale" },
            ]}
          />
        )
      }
    >
      <ScreePlot
        data={plotted}
        threshold={lambdaThreshold(result)}
        ratio={result.threshold?.value}
        method={result.threshold?.method}
        height={height}
        log={log}
        testId="scree-chart"
      />
    </ChartFrame>
  );
}
