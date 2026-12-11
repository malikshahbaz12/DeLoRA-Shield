/**
 * Compact eigenvalue preview for the Overview (SVG, no chart library, so the first route stays
 * light). Same data, colours, caption, table view and source line as the full EigenScreeChart.
 */
import type { Schemas } from "../../api/client";
import { formatNumber, formatRate } from "../../lib/format";
import { ChartFrame } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { screeCaption, screeData, ScreeTable } from "./scree";
import { useChartColors } from "./useChartColors";

const W = 320;
const H = 140;
const PAD_BOTTOM = 16;

export function ScreePreview({
  result,
  source,
  title = "Eigenvalues",
}: {
  result: Schemas["RoundResult"];
  source: Provenance;
  title?: string;
}) {
  const colors = useChartColors();
  const data = screeData(result.eigenvalues ?? []);
  const max = Math.max(...data.map((d) => d.value), 0);
  const step = data.length > 0 ? W / data.length : W;
  const barW = Math.max(1, step - 2);
  return (
    <ChartFrame
      title={title}
      units="Eigenvalues of the client Gram matrix, largest first"
      source={source}
      caption={screeCaption(result)}
      table={<ScreeTable data={data} />}
    >
      <svg
        viewBox={`0 0 ${String(W)} ${String(H)}`}
        className="h-40 w-full"
        role="img"
        aria-label={`${String(data.length)} eigenvalues; the largest is ${formatRate(data[0]?.share)} of the total`}
        data-testid="scree-preview"
        data-bars={data.length}
      >
        <line x1={0} x2={W} y1={H - PAD_BOTTOM} y2={H - PAD_BOTTOM} stroke={colors.border} />
        {data.map((d, i) => {
          const h = max > 0 ? (Math.max(0, d.value) / max) * (H - PAD_BOTTOM - 4) : 0;
          return (
            <rect
              key={d.index}
              x={i * step + 1}
              y={H - PAD_BOTTOM - h}
              width={barW}
              height={h}
              rx={1}
              fill={d.index === 1 ? colors.text : colors.muted}
              fillOpacity={d.index === 1 ? 1 : 0.55}
            >
              <title>{`${d.label}: ${formatNumber(d.value, 4)} (${formatRate(d.share)} of total)`}</title>
            </rect>
          );
        })}
        <text x={step / 2} y={H - 3} textAnchor="middle" fontSize="11" fill={colors.muted}>
          {data[0]?.label}
        </text>
        <text x={W - step / 2} y={H - 3} textAnchor="middle" fontSize="11" fill={colors.muted}>
          {data.at(-1)?.label}
        </text>
      </svg>
    </ChartFrame>
  );
}
