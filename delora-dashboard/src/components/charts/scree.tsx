/** Scree data helpers and the accessible table view, shared by the full chart and the preview (no Recharts). */
import type { Schemas } from "../../api/client";
import { formatNumber, formatRate } from "../../lib/format";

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

export function screeCaption(result: RoundResult): string {
  const t = result.threshold;
  const thr = t
    ? `threshold ${formatNumber(t.value, 4)} on ${t.statistic} (${t.method})`
    : "no threshold recorded";
  return `Spectral ratio ${formatNumber(result.spectral_ratio, 3)} · gap ${formatNumber(result.gap, 3)} · ${thr}`;
}

export function ScreeTable({ data }: { data: ScreeDatum[] }) {
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Eigenvalues</caption>
      <thead>
        <tr className="border-b border-border text-muted">
          <th scope="col" className="py-1 text-left font-medium">
            Index
          </th>
          <th scope="col" className="py-1 text-right font-medium">
            Eigenvalue
          </th>
          <th scope="col" className="py-1 text-right font-medium">
            Share of total
          </th>
        </tr>
      </thead>
      <tbody className="font-mono tabular">
        {data.map((d) => (
          <tr key={d.index} className="border-b border-border last:border-0">
            <td className="py-1">{d.label}</td>
            <td className="py-1 text-right">{formatNumber(d.value, 4)}</td>
            <td className="py-1 text-right">{formatRate(d.share)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
