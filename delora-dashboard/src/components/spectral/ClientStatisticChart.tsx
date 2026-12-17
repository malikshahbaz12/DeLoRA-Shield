/**
 * Per-client decision statistic (I-19). When the engine's recorded threshold is on a per-client
 * score (decision rule v2: projected_peer), bars show that score for every scored client with the
 * threshold as a dashed line. When the threshold is a round statistic (v1: spectral_ratio), bars
 * show the per-client spectral score with no line, and the caption says why.
 * Bar colour follows the engine verdict (ADR-006); the verdict word is in the tooltip and table.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Rectangle,
  type BarShapeProps,
} from "recharts";

import type { ClientRow, Schemas } from "../../api/client";
import { formatNumber, formatScore } from "../../lib/format";
import { scoreField } from "../../lib/scoreFields";
import { VERDICTS, type Verdict } from "../../lib/verdicts";
import { useChartColors } from "../charts/useChartColors";
import { ChartFrame } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";

export interface StatDatum {
  client_id: string;
  verdict: Verdict;
  value: number;
}

/** Which per-client score to plot, and whether the recorded threshold applies to it. */
export function statisticFor(
  result: Schemas["RoundResult"],
  clients: readonly ClientRow[],
): { key: string | null; perClient: boolean } {
  const stat = result.threshold?.statistic;
  const has = (k: string) =>
    clients.some((c) => typeof (c.scores as Record<string, unknown>)[k] === "number");
  if (stat !== undefined && has(stat)) return { key: stat, perClient: true };
  for (const k of ["spectral", "combined", "peer"]) if (has(k)) return { key: k, perClient: false };
  return { key: null, perClient: false };
}

export function statisticData(clients: readonly ClientRow[], key: string): StatDatum[] {
  return clients
    .flatMap((c) => {
      const v = (c.scores as Record<string, unknown>)[key];
      return typeof v === "number"
        ? [{ client_id: c.client_id, verdict: c.verdict, value: v }]
        : [];
    })
    .sort((a, b) => b.value - a.value || a.client_id.localeCompare(b.client_id));
}

export function ClientStatisticChart({
  result,
  clients,
  source,
  onSelect,
}: {
  result: Schemas["RoundResult"];
  clients: readonly ClientRow[];
  source: Provenance;
  onSelect: (id: string) => void;
}) {
  const colors = useChartColors();
  const { key, perClient } = statisticFor(result, clients);
  if (key === null)
    return <p className="text-sm text-ink-muted">No per-client scores in this round.</p>;
  const data = statisticData(clients, key);
  const field = scoreField(key);
  const t = result.threshold;
  const colorOf: Record<Verdict, string> = {
    ALLOW: colors.allow,
    QUARANTINE: colors.quarantine,
    BLOCK: colors.block,
    REJECT: colors.reject,
  };
  const caption =
    perClient && t
      ? `Threshold ${formatNumber(t.value, 4)} on ${t.statistic} (${t.method}); clients above it are flagged by Stage 1.`
      : t
        ? `The recorded threshold is on ${t.statistic}, a round statistic (see the spectrum); no per-client line is drawn.`
        : "No threshold recorded for this round.";
  return (
    <ChartFrame
      title={`Per-client ${field.label.toLowerCase()}`}
      units={field.help}
      source={source}
      caption={caption}
      table={
        <table className="w-full text-sm">
          <caption className="sr-only">{field.label} by client</caption>
          <thead>
            <tr className="border-b border-border text-ink-muted">
              <th scope="col" className="py-2 pr-3 text-left text-xs font-medium">
                Client
              </th>
              <th scope="col" className="py-2 pr-3 text-left text-xs font-medium">
                Verdict
              </th>
              <th scope="col" className="py-2 text-right text-xs font-medium">
                {field.label}
              </th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {data.map((d) => (
              <tr
                key={d.client_id}
                className="border-b border-border last:border-0 hover:bg-surface-sunken"
              >
                <td className="py-1.5">{d.client_id}</td>
                <td className="py-1.5 font-sans">{VERDICTS[d.verdict].label}</td>
                <td className="py-1.5 text-right font-mono">{formatScore(d.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div style={{ height: 240 }} data-testid="statistic-chart" data-bars={data.length}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
            barCategoryGap={2}
          >
            <CartesianGrid vertical={false} stroke={colors.border} />
            <XAxis
              dataKey="client_id"
              tick={false}
              tickLine={false}
              axisLine={{ stroke: colors.muted }}
            />
            <YAxis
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
              labelStyle={{ color: colors.text, fontFamily: "var(--font-mono)" }}
              formatter={(value, _n, item) => [
                `${formatScore(Number(value))} · ${VERDICTS[(item.payload as StatDatum).verdict].label}`,
                field.label,
              ]}
            />
            {perClient && t && (
              <ReferenceLine
                y={t.value}
                stroke={colors.text}
                strokeDasharray="4 3"
                label={{
                  value: `threshold (${t.method})`,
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
              cursor="pointer"
              onClick={(d: { payload?: StatDatum }) => {
                if (d.payload) onSelect(d.payload.client_id);
              }}
              shape={(props: BarShapeProps) => (
                <Rectangle {...props} fill={colorOf[(props.payload as StatDatum).verdict]} />
              )}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
