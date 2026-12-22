/**
 * SeriesChart (I-22): one or more /results series on one axis. Every line is named at its end
 * when there is room, otherwise by a legend; identity is never a colour. `ordinal` series (e.g.
 * Sybil ratio 0..60%) grow heavier and darker with their value; otherwise a fixed order of dash
 * patterns. With a readout, a table view and the source line.
 */
import { formatNumber } from "../../lib/format";
import { ChartTable } from "../charts/ChartTable";
import { axisFor, fittingLabels, linear, spreadLabels } from "../charts/plot";
import { Readout, ReadoutRow, ScaleLine, ThresholdLine, YScale } from "../charts/PlotParts";
import { useCursor } from "../charts/useCursor";
import { useWidth } from "../charts/useWidth";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import { formatInUnit, type ResultSeries } from "./gates";

export interface SeriesStyle {
  stroke: string;
  width: number;
  dash: string;
}

const TONES = [
  "var(--ds-ink-subtle)",
  "var(--ds-ink-subtle)",
  "var(--ds-ink-muted)",
  "var(--ds-ink)",
] as const;
const WEIGHTS = [1.25, 1.75, 2.25, 3] as const;
const DASHES = ["", "6 3", "2 3", "8 3 2 3"] as const;

/** Tone, weight and dash of each line. The last ordinal series is the heaviest. */
export function seriesStyles(n: number, ordinal: boolean): SeriesStyle[] {
  return Array.from({ length: n }, (_, i) => {
    if (!ordinal)
      return {
        stroke: i === 0 ? "var(--ds-ink)" : "var(--ds-ink-muted)",
        width: 2,
        dash: DASHES[i % DASHES.length] ?? "",
      };
    const level = Math.max(0, TONES.length - n + i) % TONES.length;
    return {
      stroke: TONES[level] ?? "var(--ds-ink)",
      width: WEIGHTS[level] ?? 2,
      dash: level < 1 ? "2 3" : "",
    };
  });
}

/** Rows keyed by x, one column per series id. */
export function seriesRows(series: readonly ResultSeries[]): Record<string, number | null>[] {
  const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))].sort((a, b) => a - b);
  return xs.map((x) => {
    const row: Record<string, number | null> = { x };
    for (const s of series) row[s.id] = s.points.find((p) => p.x === x)?.y ?? null;
    return row;
  });
}

/** Axis labels: whole percent for ratios, seconds with their unit, plain numbers otherwise. */
function tickLabel(value: number, decimals: number, unit: string): string {
  if (unit === "ratio") return `${formatNumber(value * 100, Math.max(0, decimals - 2))}%`;
  if (unit === "s") return `${formatNumber(value, decimals)} s`;
  return formatNumber(value, decimals);
}

export interface SeriesChartProps extends ChartPlacement {
  title: string;
  series: readonly ResultSeries[];
  ordinal?: boolean;
  reference?: { y: number; label: string } | undefined;
  yDomain?: [number, number] | undefined;
  caption?: string | undefined;
  height?: number;
  scatter?: boolean;
}

export function SeriesChart({
  title,
  series,
  ordinal = false,
  reference,
  yDomain,
  caption,
  height = 232,
  scatter = false,
  ...placement
}: SeriesChartProps) {
  const first = series[0];
  if (!first) return null;
  const rows = seriesRows(series);
  const fx = (v: number) =>
    first.x_unit === "ratio" ? formatInUnit(v, "ratio") : formatNumber(v, 0);
  const fy = (v: number | null) => formatInUnit(v, first.y_unit);
  const sources = [...new Set(series.map((s) => s.source.results_file))];
  return (
    <ChartFrame
      {...placement}
      title={title}
      units={`${series.every((x) => x.y_label === first.y_label) ? first.y_label : first.y_unit === "ratio" ? "Rate" : "Value"} by ${first.x_label.toLowerCase()}`}
      source={{ endpoint: "GET /api/v1/results", artifact: sources.join(", ") }}
      {...(caption !== undefined ? { caption } : {})}
      table={
        <ChartTable
          caption={title}
          columns={[
            { key: "x", label: first.x_label, mono: true },
            ...series.map((s) => ({ key: s.id, label: s.label, numeric: true })),
          ]}
          rows={rows.map((r) => ({
            key: String(r.x),
            cells: [fx(r.x ?? 0), ...series.map((s) => fy(r[s.id] ?? null))],
          }))}
        />
      }
    >
      <LinePlot
        title={title}
        series={series}
        styles={seriesStyles(series.length, ordinal)}
        rows={rows}
        reference={reference}
        yDomain={yDomain}
        height={height}
        scatter={scatter}
        fx={fx}
        fy={fy}
      />
    </ChartFrame>
  );
}

const LEFT = 56;
const TOP = 16;
const FOOT = 28;
/** Average width of one 12 px character of the interface typeface. */
const CHAR_PX = 6.4;

function LinePlot({
  title,
  series,
  styles,
  rows,
  reference,
  yDomain,
  height,
  scatter,
  fx,
  fy,
}: {
  title: string;
  series: readonly ResultSeries[];
  styles: readonly SeriesStyle[];
  rows: readonly Record<string, number | null>[];
  reference: { y: number; label: string } | undefined;
  yDomain: [number, number] | undefined;
  height: number;
  scatter: boolean;
  fx: (v: number) => string;
  fy: (v: number | null) => string;
}) {
  const [box, width] = useWidth<HTMLDivElement>(480);
  const floor = height - FOOT;
  const unit = series[0]?.y_unit ?? "";
  const values = rows.flatMap((r) =>
    series.flatMap((s) => {
      const v = r[s.id];
      return typeof v === "number" ? [v] : [];
    }),
  );
  const axis = axisFor(values, {
    include: reference === undefined ? [0] : [0, reference.y],
    ...(yDomain === undefined ? {} : { domain: yDomain }),
  });
  const y = linear(axis, floor, TOP);
  const ends = series.map((s) => {
    const last = [...rows].reverse().find((r) => typeof r[s.id] === "number");
    return y(last?.[s.id] ?? 0);
  });
  const margin = Math.ceil(Math.max(...series.map((s) => s.label.length)) * CHAR_PX) + 16;
  const placed =
    series.length > 1 && margin < width / 3
      ? spreadLabels(ends, { top: TOP, bottom: floor })
      : null;
  const right = width - (placed === null ? 16 : margin);
  const xValues = rows.map((r) => r.x ?? 0);
  const x = linear(
    { min: Math.min(...xValues), max: Math.max(...xValues) },
    LEFT + 12,
    right - (placed === null ? 12 : 4),
  );
  const xs = xValues.map((v) => (xValues.length > 1 ? x(v) : (LEFT + right) / 2));
  const cursor = useCursor(xs);
  const at = cursor.shown;
  const labelled = fittingLabels(
    xs,
    xValues.map((v) => fx(v).length * CHAR_PX),
    xValues.map((_, i) => i === 0 || i === xValues.length - 1),
  );
  const row = at === null ? undefined : rows[at];
  return (
    <>
      {series.length > 1 && placed === null && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label={`${title} legend`}>
          {series.map((s, i) => (
            <li key={s.id} className="flex items-center gap-1.5">
              <svg width="24" height="8" aria-hidden>
                <line
                  x1="0"
                  x2="24"
                  y1="4"
                  y2="4"
                  stroke={styles[i]?.stroke}
                  strokeWidth={styles[i]?.width}
                  strokeDasharray={styles[i]?.dash}
                />
              </svg>
              {s.label}
            </li>
          ))}
        </ul>
      )}
      <div
        ref={box}
        role="group"
        aria-label={`${title}: ${series.map((s) => s.label).join(", ")}. Left and Right read the values.`}
        className="relative"
        data-testid="series-chart"
        data-series={series.length}
        {...cursor.props}
      >
        <svg width={width} height={height} aria-hidden className="block">
          <YScale
            axis={axis}
            y={y}
            left={LEFT}
            right={right}
            format={(v, d) => tickLabel(v, d, unit)}
          />
          <ScaleLine x={LEFT} top={TOP} bottom={floor} />
          <line
            x1={LEFT}
            x2={right}
            y1={floor + 0.5}
            y2={floor + 0.5}
            className="stroke-ink-subtle"
          />
          {at !== null && (
            <line x1={xs[at]} x2={xs[at]} y1={TOP} y2={floor} className="stroke-border-strong" />
          )}
          {series.map((s, i) => {
            const style = styles[i];
            const points = rows.flatMap((r, j) => {
              const v = r[s.id];
              return typeof v === "number" ? [[xs[j] ?? 0, y(v)] as const] : [];
            });
            return (
              <g key={s.id} data-series-id={s.id}>
                {!scatter && (
                  <polyline
                    points={points.map((p) => p.join(",")).join(" ")}
                    fill="none"
                    stroke={style?.stroke}
                    strokeWidth={style?.width}
                    strokeDasharray={style?.dash}
                    strokeLinejoin="round"
                  />
                )}
                {points.map(([px, py]) => (
                  <circle
                    key={px}
                    cx={px}
                    cy={py}
                    r={4}
                    fill={style?.stroke}
                    strokeWidth={2}
                    className="stroke-surface"
                  />
                ))}
                {placed !== null && (
                  <text
                    x={right + 8}
                    y={placed[i]}
                    dy="0.32em"
                    className={
                      i === series.length - 1 || styles.every((st) => st.width === 2)
                        ? "fill-ink text-xs"
                        : "fill-ink-muted text-xs"
                    }
                  >
                    {s.label}
                  </text>
                )}
              </g>
            );
          })}
          {reference !== undefined && (
            <ThresholdLine
              y={y(reference.y)}
              left={LEFT}
              right={right}
              label={reference.label}
              inside
            />
          )}
          {xValues.map((v, i) =>
            labelled[i] === true ? (
              <text
                key={v}
                x={xs[i]}
                y={height - 8}
                textAnchor="middle"
                className="tabular fill-ink-muted text-xs"
              >
                {fx(v)}
              </text>
            ) : null,
          )}
        </svg>
        {row !== undefined && at !== null && (
          <Readout x={xs[at] ?? 0} y={TOP} width={width}>
            <span className="mb-1 block text-xs font-medium">
              {series[0]?.x_label} {fx(row.x ?? 0)}
            </span>
            {series.map((s) => (
              <ReadoutRow key={s.id} name={s.label} value={fy(row[s.id] ?? null)} />
            ))}
          </Readout>
        )}
      </div>
    </>
  );
}
