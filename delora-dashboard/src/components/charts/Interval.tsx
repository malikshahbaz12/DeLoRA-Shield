/**
 * The 95% interval of a counted rate: a thin line with a mark at each end. `IntervalLine` lies on a
 * ruler that runs from zero to `max` (gates, comparisons); `IntervalBar` stands at a point of a
 * plot. Both draw the numbers the API gives; nothing is estimated here.
 */
import { cn } from "../../lib/cn";

export function IntervalLine({
  low,
  high,
  max,
  className,
}: {
  low: number;
  high: number;
  /** The end of the ruler. */
  max: number;
  /** Colour of the line and its ends. */
  className?: string;
}) {
  const part = (v: number) => `${String((v / (max || 1)) * 100)}%`;
  return (
    <span
      aria-hidden
      data-testid="interval"
      className={cn("absolute top-1/2 h-2 -translate-y-1/2 border-x border-ink", className)}
      style={{ left: part(low), width: part(high - low) }}
    >
      <span className="absolute inset-x-0 top-1/2 border-t border-inherit" />
    </span>
  );
}

const CAP = 3;

export function IntervalBar({
  x,
  y,
  low,
  high,
  stroke,
  series,
}: {
  x: number;
  y: (v: number) => number;
  low: number;
  high: number;
  stroke: string;
  series: string;
}) {
  const [top, bottom] = [y(high), y(low)];
  return (
    <g
      data-testid="interval"
      data-series={series}
      data-low={low}
      data-high={high}
      stroke={stroke}
      strokeWidth={1}
    >
      <line x1={x} x2={x} y1={top} y2={bottom} />
      <line x1={x - CAP} x2={x + CAP} y1={top} y2={top} />
      <line x1={x - CAP} x2={x + CAP} y1={bottom} y2={bottom} />
    </g>
  );
}
