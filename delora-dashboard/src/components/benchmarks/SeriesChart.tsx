/**
 * SeriesChart (I-22): one or more /results series on one axis, with a legend (identity is never
 * colour alone: each line also has its own dash pattern), a table view and the source line.
 * `ordinal` series (e.g. Sybil ratio 0..60%) use one hue from light to dark; otherwise a fixed
 * order of text, accent and muted inks.
 */
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatNumber } from "../../lib/format";
import { useChartColors } from "../charts/useChartColors";
import { ChartFrame } from "../shared/ChartFrame";
import { formatInUnit, type ResultSeries } from "./gates";

const DASHES = ["", "6 3", "2 3", "8 3 2 3"];

export interface SeriesStyle {
  stroke: string;
  opacity: number;
  dash: string;
}

export function seriesStyles(
  n: number,
  colors: ReturnType<typeof useChartColors>,
  ordinal: boolean,
): SeriesStyle[] {
  if (ordinal) {
    return Array.from({ length: n }, (_, i) => ({
      stroke: colors.accent,
      opacity: n === 1 ? 1 : 0.3 + (0.7 * i) / (n - 1),
      dash: DASHES[(n - 1 - i) % DASHES.length] ?? "",
    }));
  }
  return Array.from({ length: n }, (_, i) => ({
    stroke: colors.series[i % colors.series.length] ?? colors.text,
    opacity: 1,
    dash: DASHES[i % DASHES.length] ?? "",
  }));
}

/** Rows keyed by x, one column per series id (Recharts' shape). */
export function seriesRows(series: readonly ResultSeries[]): Record<string, number | null>[] {
  const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))].sort((a, b) => a - b);
  return xs.map((x) => {
    const row: Record<string, number | null> = { x };
    for (const s of series) row[s.id] = s.points.find((p) => p.x === x)?.y ?? null;
    return row;
  });
}

export interface SeriesChartProps {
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
  height = 220,
  scatter = false,
}: SeriesChartProps) {
  const colors = useChartColors();
  const first = series[0];
  if (!first) return null;
  const styles = seriesStyles(series.length, colors, ordinal);
  const rows = seriesRows(series);
  const fx = (v: number) =>
    first.x_unit === "ratio" ? formatInUnit(v, "ratio") : formatNumber(v, 0);
  const fy = (v: number | null) => formatInUnit(v, first.y_unit);
  const sources = [...new Set(series.map((s) => s.source.results_file))];
  return (
    <ChartFrame
      title={title}
      units={`${series.every((x) => x.y_label === first.y_label) ? first.y_label : first.y_unit === "ratio" ? "Rate" : "Value"} by ${first.x_label.toLowerCase()}`}
      source={{ endpoint: "GET /api/v1/results", artifact: sources.join(", ") }}
      {...(caption !== undefined ? { caption } : {})}
      table={
        <table className="w-full text-sm">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr className="border-b border-border text-ink-muted">
              <th scope="col" className="py-2 pr-3 text-left text-xs font-medium">
                {first.x_label}
              </th>
              {series.map((s) => (
                <th key={s.id} scope="col" className="py-2 text-right text-xs font-medium">
                  {s.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono">
            {rows.map((r) => (
              <tr
                key={String(r.x)}
                className="border-b border-border last:border-0 hover:bg-surface-sunken"
              >
                <td className="py-1.5">{fx(r.x ?? 0)}</td>
                {series.map((s) => (
                  <td key={s.id} className="py-1.5 text-right font-mono">
                    {fy(r[s.id] ?? null)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      {series.length > 1 && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label={`${title} legend`}>
          {series.map((s, i) => {
            const st = styles[i];
            return (
              <li key={s.id} className="flex items-center gap-1.5">
                <svg width="20" height="8" aria-hidden>
                  <line
                    x1="0"
                    x2="20"
                    y1="4"
                    y2="4"
                    stroke={st?.stroke}
                    strokeOpacity={st?.opacity}
                    strokeWidth="2"
                    strokeDasharray={st?.dash}
                  />
                </svg>
                {s.label}
              </li>
            );
          })}
        </ul>
      )}
      <div style={{ height }} data-testid="series-chart" data-series={series.length}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={colors.border} />
            <XAxis
              dataKey="x"
              type="number"
              domain={["dataMin", "dataMax"]}
              ticks={rows.map((r) => r.x ?? 0)}
              tickFormatter={fx}
              tick={{ fill: colors.muted, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: colors.muted }}
            />
            <YAxis
              domain={yDomain ?? [0, "auto"]}
              tickFormatter={(v: number) => fy(v)}
              tick={{ fill: colors.muted, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={56}
            />
            <Tooltip
              contentStyle={{
                background: colors.surface,
                border: `1px solid ${colors.border}`,
                borderRadius: 4,
                fontSize: 13,
              }}
              labelStyle={{ color: colors.text }}
              labelFormatter={(x) => `${first.x_label} ${typeof x === "number" ? fx(x) : ""}`}
              formatter={(v, name) => [
                fy(typeof v === "number" ? v : null),
                series.find((s) => s.id === name)?.label ?? String(name),
              ]}
            />
            {reference && (
              <ReferenceLine
                ifOverflow="extendDomain"
                y={reference.y}
                stroke={colors.text}
                strokeDasharray="4 3"
                label={{
                  value: reference.label,
                  position: "insideTopRight",
                  fill: colors.muted,
                  fontSize: 12,
                }}
              />
            )}
            {series.map((s, i) => {
              const st = styles[i] ?? { stroke: colors.text, opacity: 1, dash: "" };
              return (
                <Line
                  key={s.id}
                  dataKey={s.id}
                  name={s.id}
                  type="linear"
                  stroke={st.stroke}
                  strokeOpacity={st.opacity}
                  strokeDasharray={st.dash}
                  strokeWidth={scatter ? 0 : 2}
                  dot={{
                    r: 4,
                    fill: st.stroke,
                    fillOpacity: st.opacity,
                    stroke: colors.surface,
                    strokeWidth: 2,
                  }}
                  connectNulls
                  isAnimationActive={false}
                />
              );
            })}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
