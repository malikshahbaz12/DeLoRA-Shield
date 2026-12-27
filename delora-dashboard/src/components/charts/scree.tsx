/** Scree data helpers, the plot and its table view, shared by the full chart and the preview. */
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatNumber, formatRate } from "../../lib/format";
import { ChartTable } from "./ChartTable";
import { axisFor, fittingLabels, linear, logarithmic, logAxisFor } from "./plot";
import { GLIDE, placed, Readout, ReadoutRow, ScaleLine, ThresholdLine, YScale } from "./PlotParts";
import { noThreshold } from "./statistic";
import { useCursor } from "./useCursor";
import { useWidth } from "./useWidth";

type RoundResult = Schemas["RoundResult"];

export interface ScreeDatum {
  index: number;
  label: string;
  value: number;
  share: number;
}

export function screeData(eigenvalues: readonly number[]): ScreeDatum[] {
  const sorted = [...eigenvalues].sort((a, b) => b - a);
  const total = sorted.reduce((a, b) => a + Math.max(0, b), 0);
  return sorted.map((value, i) => ({
    index: i + 1,
    label: `λ${String(i + 1)}`,
    value,
    share: total > 0 ? Math.max(0, value) / total : 0,
  }));
}

/** The lambda_1 value at which the engine's spectral-ratio threshold is crossed, if applicable. */
export function lambdaThreshold(result: RoundResult): number | null {
  const t = result.threshold;
  if (t?.statistic !== "spectral_ratio") return null;
  const total = (result.eigenvalues ?? []).reduce((a, b) => a + Math.max(0, b), 0);
  return t.value * total;
}

/** The sentence under the spectrum: the first eigenvalue's share and its lead over the second. */
export function screeCaption(result: RoundResult): string {
  const facts = `Spectral ratio ${formatNumber(result.spectral_ratio, 3)}, gap ${formatNumber(result.gap, 3)}.`;
  const t = result.threshold;
  if (t === null) return `${facts} ${noThreshold(result)}`;
  return t.statistic === "spectral_ratio"
    ? `${facts} The round is flagged when the ratio passes ${formatNumber(t.value, 3)}.`
    : `${facts} This round's threshold is on each client's score, not on the spectrum.`;
}

/** The same for the small spectrum, whose first bar already carries its share. */
export function screeNote(result: RoundResult): string {
  const t = result.threshold;
  if (t === null) return noThreshold(result);
  return t.statistic === "spectral_ratio"
    ? `Flagged when the first passes ${formatRate(t.value)} of the total.`
    : "The threshold is on each client's score.";
}

export function ScreeTable({ data }: { data: ScreeDatum[] }) {
  return (
    <ChartTable
      caption="Eigenvalues"
      columns={[
        { key: "index", label: "Index", mono: true },
        { key: "value", label: "Eigenvalue", numeric: true },
        { key: "share", label: "Share of total", numeric: true },
      ]}
      rows={data.map((d) => ({
        key: String(d.index),
        cells: [d.label, formatNumber(d.value, 4), formatRate(d.share)],
      }))}
    />
  );
}

const LEFT = 48;
const TOP = 28;
const FOOT = 24;

/** Where the words over the first bar stand: right above it, or above the firewall's line when that
 *  would run through them. */
export function shareBase(bar: number, line: number | null): number {
  const base = Math.max(12, Math.round(bar) - 8);
  const crossed = line !== null && line > base - 13 && line < base + 6;
  return crossed ? Math.max(12, Math.round(line) - 6) : base;
}

/**
 * Bars for the eigenvalues, largest first. The first is ink and carries its share of the total;
 * the others are grey. The firewall's line is drawn only when the engine's threshold is on the
 * spectral ratio, because only then can it be read on this axis.
 */
export function ScreePlot({
  data,
  threshold,
  ratio,
  method,
  height,
  log = false,
  testId,
}: {
  data: readonly ScreeDatum[];
  threshold: number | null;
  /** The recorded threshold: the share of the total that the line stands for. */
  ratio?: number | undefined;
  method?: string | undefined;
  height: number;
  log?: boolean;
  testId: string;
}) {
  const [box, width] = useWidth<HTMLDivElement>(420);
  // The last bar's label is wider than its bar when there are many.
  const right = width - (threshold === null ? 10 : 104);
  const floor = height - FOOT;
  const values = data.map((d) => d.value);
  const axis = log
    ? logAxisFor(values)
    : axisFor(values, { include: threshold === null ? [0] : [0, threshold], headroom: 0.02 });
  const y = log ? logarithmic(axis, floor, TOP) : linear(axis, floor, TOP);
  const step = (right - LEFT) / Math.max(1, data.length);
  const bar = Math.max(2, Math.min(28, step - 2));
  const xs = data.map((_, i) => LEFT + (i + 0.5) * step);
  const cursor = useCursor(xs);
  const read = cursor.shown === null ? undefined : data[cursor.shown];
  // One width for all, so that the labels keep one distance.
  const widest = Math.max(...data.map((d) => d.label.length)) * 7;
  const labelled = fittingLabels(
    xs,
    data.map(() => widest),
    data.map((_, i) => i === 0 || i === data.length - 1),
    8,
  );
  const first = data[0];
  return (
    <div
      ref={box}
      role="group"
      aria-label={`${String(data.length)} eigenvalues; the largest is ${formatRate(first?.share)} of the total. Left and Right read the values.`}
      className="relative"
      data-testid={testId}
      data-bars={data.length}
      {...cursor.props}
    >
      <svg width={width} height={height} aria-hidden className="block">
        <YScale axis={axis} y={y} left={LEFT} right={right} format={formatNumber} />
        <ScaleLine x={LEFT} top={TOP} bottom={floor} />
        {data.map((d, i) => {
          const x = Math.round((xs[i] ?? 0) - bar / 2);
          const top = Math.min(floor, Math.round(y(Math.max(axis.min, d.value))));
          return (
            <rect
              key={d.index}
              y={-1}
              width={bar}
              height={1}
              style={placed(x, floor, Math.max(1, floor - top))}
              className={cn(
                GLIDE,
                d.index === 1 || cursor.shown === i ? "fill-ink" : "fill-border-strong",
              )}
            />
          );
        })}
        <line
          x1={LEFT}
          x2={right}
          y1={floor + 0.5}
          y2={floor + 0.5}
          className="stroke-ink-subtle"
        />
        {threshold !== null && threshold >= axis.min && (
          <ThresholdLine
            y={y(threshold)}
            left={LEFT}
            right={right}
            label={ratio === undefined ? "threshold" : `threshold ${formatRate(ratio)}`}
            note={method}
            firewall
          />
        )}
        {first !== undefined && (
          <text
            x={Math.round((xs[0] ?? 0) - bar / 2)}
            y={shareBase(
              y(first.value),
              threshold !== null && threshold >= axis.min ? y(threshold) : null,
            )}
            className="tabular fill-ink text-xs font-medium"
          >
            {formatRate(first.share)} of the total
          </text>
        )}
        {data.map((d, i) =>
          labelled[i] === true ? (
            <text
              key={d.index}
              x={xs[i]}
              y={height - 6}
              textAnchor="middle"
              className={d.index === 1 ? "fill-ink text-xs" : "fill-ink-muted text-xs"}
            >
              {d.label}
            </text>
          ) : null,
        )}
      </svg>
      {read !== undefined && cursor.shown !== null && (
        <Readout x={xs[cursor.shown] ?? 0} y={TOP} width={width}>
          <ReadoutRow name={read.label} value={formatNumber(read.value, 4)} />
          <ReadoutRow name="Share of total" value={formatRate(read.share)} />
        </Readout>
      )}
    </div>
  );
}
