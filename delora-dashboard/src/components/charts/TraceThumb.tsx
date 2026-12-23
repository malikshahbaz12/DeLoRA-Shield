/**
 * TraceThumb: the round trace at the size of a thumbnail, for choosing a run. The same needles and
 * the same threshold as RoundTrace, without axis, names or keyboard; the sentence that stands under
 * the large one is its accessible name. Nothing is drawn when no client has a score.
 */
import type { ClientRow, Schemas } from "../../api/client";
import { VERDICTS } from "../../lib/verdicts";
import { axisFor, linear } from "./plot";
import { traceSentence } from "./RoundTrace";
import { statisticFor, traceData } from "./statistic";

const PAD = 4;

export function TraceThumb({
  result,
  clients,
  width,
  height = 72,
}: {
  result: Schemas["RoundResult"];
  clients: readonly ClientRow[];
  width: number;
  height?: number;
}) {
  const { key, perClient } = statisticFor(result, clients);
  if (key === null) return null;
  const data = traceData(clients, key);
  const threshold = perClient ? (result.threshold?.value ?? null) : null;
  const axis = axisFor(
    data.flatMap((d) => (d.value === null ? [] : [d.value])),
    { include: threshold === null ? [0] : [0, threshold] },
  );
  const y = linear(axis, height - PAD, PAD);
  const zero = Math.round(y(0)) + 0.5;
  const step = (width - 2 * PAD) / Math.max(1, data.length);
  return (
    <svg
      width={width}
      height={height}
      role="img"
      aria-label={traceSentence(data, result, perClient)}
      data-testid="trace-thumb"
      className="block max-w-full"
    >
      <line x1={0} x2={width} y1={zero} y2={zero} className="stroke-border-strong" />
      {threshold !== null && (
        <line
          x1={0}
          x2={width}
          y1={Math.round(y(threshold)) + 0.5}
          y2={Math.round(y(threshold)) + 0.5}
          strokeDasharray="4 3"
          className="stroke-ink"
        />
      )}
      {data.map((d, i) => {
        if (d.value === null) return null;
        const x = PAD + (i + 0.5) * step;
        const over = threshold !== null && d.value > threshold;
        return (
          <g key={d.client_id} style={{ color: `var(${VERDICTS[d.verdict].cssVar})` }}>
            <line
              x1={x}
              x2={x}
              y1={zero}
              y2={y(d.value)}
              stroke="currentColor"
              strokeWidth={over ? 2 : 1.25}
            />
            <circle cx={x} cy={y(d.value)} r={over ? 2.5 : 2} fill="currentColor" />
          </g>
        );
      })}
    </svg>
  );
}
