/**
 * Eigenvalue scree (I-19): bars for lambda_1..lambda_n in descending order, lambda_1 in the text
 * colour and the rest in muted slate. A dashed reference line is drawn only when the engine's
 * threshold is on the spectral ratio (decision rule v1): lambda_1 > tau * sum(lambda) is exactly
 * the engine's test. For v2 the threshold applies per client (projected peer score), so no line
 * is drawn on this axis and the caption says so.
 */
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Rectangle,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type BarShapeProps,
} from "recharts";

import type { Schemas } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { formatNumber, formatRate } from "../../lib/format";
import { ChartFrame } from "../shared/ChartFrame";
import { lambdaThreshold, screeCaption, screeData, ScreeTable, type ScreeDatum } from "./scree";

export { lambdaThreshold, screeCaption, screeData, ScreeTable, type ScreeDatum };
import type { Provenance } from "../shared/ProvenanceTooltip";
import { useChartColors } from "./useChartColors";

type RoundResult = Schemas["RoundResult"];

export interface EigenScreeChartProps {
  result: RoundResult;
  source: Provenance;
  compact?: boolean;
  title?: string;
}

export function EigenScreeChart({
  result,
  source,
  compact = false,
  title = "Eigenvalue spectrum",
}: EigenScreeChartProps) {
  const colors = useChartColors();
  const [log, setLog] = useState(false);
  const data = screeData(result.eigenvalues ?? []);
  const line = lambdaThreshold(result);
  // Log scale cannot show zero or negative eigenvalues (numerical zeros): they are omitted there.
  const plotted = log ? data.filter((d) => d.value > 0) : data;
  const height = compact ? 160 : 280;
  return (
    <ChartFrame
      title={title}
      units="Eigenvalues of the client Gram matrix, largest first"
      source={source}
      caption={screeCaption(result)}
      table={<ScreeTable data={data} />}
      actions={
        compact ? undefined : (
          <Button
            size="sm"
            variant="ghost"
            aria-pressed={log}
            onClick={() => {
              setLog(!log);
            }}
          >
            {log ? "Linear scale" : "Log scale"}
          </Button>
        )
      }
    >
      <div style={{ height }} data-testid="scree-chart" data-bars={plotted.length}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={plotted}
            margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
            barCategoryGap={2}
          >
            <CartesianGrid vertical={false} stroke={colors.border} />
            <XAxis
              dataKey="label"
              tick={{ fill: colors.muted, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: colors.muted }}
              interval="preserveStartEnd"
              minTickGap={8}
            />
            <YAxis
              scale={log ? "log" : "auto"}
              domain={log ? ["auto", "auto"] : [0, "auto"]}
              allowDataOverflow={log}
              tick={{ fill: colors.muted, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={44}
              tickFormatter={(v: number) => formatNumber(v, 2)}
            />
            <Tooltip
              cursor={{ fill: colors.border, opacity: 0.4 }}
              contentStyle={{
                background: colors.surface,
                border: `1px solid ${colors.border}`,
                borderRadius: 4,
                fontSize: 13,
              }}
              labelStyle={{ color: colors.text }}
              formatter={(value, _name, item) => {
                const d = item.payload as ScreeDatum;
                return [
                  `${formatNumber(Number(value), 4)} · ${formatRate(d.share)} of total`,
                  d.label,
                ];
              }}
              labelFormatter={(label) =>
                `Index ${typeof label === "string" || typeof label === "number" ? String(label) : ""}`
              }
            />
            {line !== null && (
              <ReferenceLine
                y={line}
                stroke={colors.text}
                strokeDasharray="4 3"
                label={{
                  value: `threshold (${result.threshold?.method ?? ""})`,
                  position: "insideTopRight",
                  fill: colors.muted,
                  fontSize: 12,
                }}
              />
            )}
            <Bar
              dataKey="value"
              isAnimationActive={false}
              radius={[2, 2, 0, 0]}
              shape={(props: BarShapeProps) => {
                const first = (props.payload as ScreeDatum).index === 1;
                return (
                  <Rectangle
                    {...props}
                    fill={first ? colors.text : colors.muted}
                    fillOpacity={first ? 1 : 0.55}
                  />
                );
              }}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      {line === null && result.threshold !== null && (
        <p className="mt-1 text-xs text-ink-muted">
          The {result.threshold.statistic} threshold applies to each client, not to the eigenvalues;
          see the per-client chart.
        </p>
      )}
    </ChartFrame>
  );
}
