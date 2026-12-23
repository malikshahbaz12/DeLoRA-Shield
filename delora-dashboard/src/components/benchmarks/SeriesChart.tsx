/**
 * SeriesChart (I-22): one or more /results series on one axis. Every line is named at its end
 * when there is room, otherwise by a legend; identity is never a colour. `ordinal` series (e.g.
 * Sybil ratio 0..60%) grow heavier and darker with their value; otherwise a fixed order of dash
 * patterns. A counted rate carries its 95% interval at every point; the points of one ratio then
 * stand a little apart, so that their intervals do not cover each other. `others` are single
 * measurements of other runs, drawn as rings. With a readout, a table view and the source line.
 */
import type { Schemas } from "../../api/client";
import { formatNumber, formatOf, formatShare } from "../../lib/format";
import { ChartTable } from "../charts/ChartTable";
import { IntervalBar } from "../charts/Interval";
import { axisFor, fittingLabels, linear, spreadLabels } from "../charts/plot";
import { Readout, ReadoutRow, ScaleLine, ThresholdLine, YScale } from "../charts/PlotParts";
import { useCursor } from "../charts/useCursor";
import { useWidth } from "../charts/useWidth";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import { CONFIDENCE, formatInUnit, formatRange, type ResultSeries } from "./gates";

type Point = Schemas["SeriesPoint"];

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
  /** What is drawn by what; read from the series when it is not given. */
  units?: string;
  series: readonly ResultSeries[];
  /** Series of one point each, from other runs. */
  others?: readonly ResultSeries[];
  ordinal?: boolean;
  reference?: { y: number; label: string } | undefined;
  yDomain?: [number, number] | undefined;
  caption?: string | undefined;
  height?: number;
  scatter?: boolean;
}

/** The values as rows of their own, with the count and the interval: for counted rates, and when
 *  other runs stand beside the line. */
function longRows(
  series: readonly ResultSeries[],
  others: readonly ResultSeries[],
  fx: (v: number) => string,
  fy: (v: number | null) => string,
) {
  return [...series, ...others]
    .flatMap((s, i) => s.points.map((p) => ({ s, p, i })))
    .sort((a, b) => a.p.x - b.p.x || a.i - b.i)
    .map(({ s, p }) => ({
      key: `${s.id}:${String(p.x)}`,
      cells: [
        fx(p.x),
        s.label,
        fy(p.y),
        p.count === null ? (
          "—"
        ) : (
          <span className="block py-0.5 text-xs leading-4">
            <span className="block">{formatOf(p.count)}</span>
            <span className="block text-ink-muted">{formatRange(p.count)}</span>
          </span>
        ),
      ],
    }));
}

export function SeriesChart({
  title,
  units,
  series,
  others = [],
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
  // a share of attackers is a setting of the run, not a measurement
  const fx = (v: number) => (first.x_unit === "ratio" ? formatShare(v) : formatNumber(v, 0));
  const fy = (v: number | null) => formatInUnit(v, first.y_unit);
  const sources = [...new Set([...series, ...others].map((s) => s.source.results_file))];
  const counted = series.some((s) => s.points.some((p) => p.count !== null));
  const long = counted || others.length > 0;
  return (
    <ChartFrame
      {...placement}
      title={title}
      units={
        units ??
        `${series.every((x) => x.y_label === first.y_label) ? first.y_label : first.y_unit === "ratio" ? "Rate" : "Value"} by ${first.x_label.toLowerCase()}`
      }
      source={{
        endpoint: "GET /api/v1/results",
        artifact:
          others.length > 0 ? `${first.source.results_file} and others` : sources.join(", "),
      }}
      {...(caption !== undefined ? { caption } : {})}
      table={
        long ? (
          <ChartTable
            caption={title}
            columns={[
              { key: "x", label: first.x_label, mono: true },
              { key: "name", label: counted ? "Measure" : "Run", mono: !counted },
              { key: "y", label: counted ? "Rate" : "Time", numeric: true },
              ...(counted
                ? [{ key: "interval", label: `Count, ${CONFIDENCE} interval`, numeric: true }]
                : []),
            ]}
            rows={longRows(series, others, fx, fy)}
          />
        ) : (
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
        )
      }
    >
      <LinePlot
        title={title}
        series={series}
        others={others}
        counted={counted}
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
/** How far the points of one x stand apart when each carries an interval. */
const APART = 9;

function LinePlot({
  title,
  series,
  others,
  counted,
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
  others: readonly ResultSeries[];
  counted: boolean;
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
  const rings = others.flatMap((s) => s.points.flatMap((p) => (p.y === null ? [] : [{ s, p }])));
  const top = rings.reduce<{ s: ResultSeries; p: Point } | null>(
    (most, r) => (most === null || (r.p.y ?? 0) > (most.p.y ?? 0) ? r : most),
    null,
  );
  const spread = counted && series.length > 1 ? APART : 0;
  const shift = (i: number) => (i - (series.length - 1) / 2) * spread;
  const axis = axisFor([...values, ...rings.map((r) => r.p.y ?? 0)], {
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
    LEFT + 12 + spread,
    right - (placed === null ? 12 : 4) - spread,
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
  const beside = row === undefined ? [] : rings.filter((r) => r.p.x === row.x);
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
              return typeof v === "number" ? [[(xs[j] ?? 0) + shift(i), y(v)] as const] : [];
            });
            return (
              <g key={s.id} data-series-id={s.id}>
                {s.points.map((p) =>
                  p.count === null ? null : (
                    <IntervalBar
                      key={p.x}
                      x={(xs[xValues.indexOf(p.x)] ?? 0) + shift(i)}
                      y={y}
                      low={p.count.low}
                      high={p.count.high}
                      stroke={style?.stroke ?? "var(--ds-ink)"}
                      series={s.id}
                    />
                  ),
                )}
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
          {rings.map(({ s, p }) => (
            <circle
              key={s.id}
              data-testid="other-run"
              cx={x(p.x)}
              cy={y(p.y ?? 0)}
              r={3.5}
              strokeWidth={1.5}
              className="fill-surface stroke-ink-muted"
            />
          ))}
          {top !== null && (
            <text
              x={x(top.p.x) + 9}
              y={y(top.p.y ?? 0)}
              dy="0.32em"
              className="tabular fill-ink text-xs"
            >
              {fy(top.p.y)}, {top.s.label}
            </text>
          )}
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
            {series.map((s) => {
              const count = s.points.find((p) => p.x === row.x)?.count ?? null;
              return (
                <ReadoutRow
                  key={s.id}
                  name={s.label}
                  value={
                    <>
                      {fy(row[s.id] ?? null)}
                      {count !== null && (
                        <span className="ml-3 inline-block w-14 text-right text-xs text-ink-muted">
                          {formatOf(count)}
                        </span>
                      )}
                    </>
                  }
                />
              );
            })}
            {beside.map(({ s, p }) => (
              <ReadoutRow key={s.id} name={s.label} value={fy(p.y)} />
            ))}
          </Readout>
        )}
      </div>
    </>
  );
}
