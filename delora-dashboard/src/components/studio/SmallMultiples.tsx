/**
 * Small multiples (I-32 comparison): one small chart per arm, all on one shared y scale and the
 * same rounds on x, so the arms compare at a glance. One series per chart (no legend: the panel
 * title names it), drawn in ink; every mark has a hover title, and the same numbers are in the
 * table below the charts. Bars for counts, a line with markers for rates.
 */
import { cn } from "../../lib/cn";

export interface Multiple {
  id: string;
  title: string;
  /** One value per round; null: not measured in that round. */
  values: (number | null)[];
}

const W = 220;
const H = 120;
const PAD = { l: 30, r: 6, t: 8, b: 20 };

export function SmallMultiples({
  label,
  rounds,
  items,
  yMax,
  kind,
  format,
}: {
  label: string;
  rounds: readonly number[];
  items: readonly Multiple[];
  /** The shared top of the y scale. */
  yMax: number;
  kind: "bar" | "line";
  format: (v: number) => string;
}) {
  const plotW = W - PAD.l - PAD.r;
  const plotH = H - PAD.t - PAD.b;
  const n = Math.max(1, rounds.length);
  const step = plotW / n;
  const top = yMax > 0 ? yMax : 1;
  const y = (v: number) => PAD.t + plotH - (v / top) * plotH;
  const x = (i: number) => PAD.l + i * step + step / 2;
  return (
    <figure className="space-y-2" aria-label={label}>
      <figcaption className="text-sm font-medium">{label}</figcaption>
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4" data-testid="multiples">
        {items.map((it) => (
          <li key={it.id} className="rounded-md border border-border bg-surface p-2">
            <p className="mb-1 text-xs font-medium">{it.title}</p>
            <svg
              viewBox={`0 0 ${String(W)} ${String(H)}`}
              className="h-auto w-full"
              role="img"
              aria-label={`${label}, ${it.title}`}
              data-ymax={top}
            >
              {[0, top].map((t) => (
                <g key={t}>
                  <line
                    x1={PAD.l}
                    x2={W - PAD.r}
                    y1={y(t)}
                    y2={y(t)}
                    className="stroke-border"
                    strokeWidth={1}
                  />
                  <text
                    x={PAD.l - 4}
                    y={y(t) + 3}
                    textAnchor="end"
                    className="fill-ink-muted text-[10px]"
                  >
                    {format(t)}
                  </text>
                </g>
              ))}
              {rounds.map((r, i) => (
                <text
                  key={r}
                  x={x(i)}
                  y={H - 6}
                  textAnchor="middle"
                  className="fill-ink-muted text-[10px]"
                >
                  {r}
                </text>
              ))}
              {kind === "bar" &&
                it.values.map((v, i) => {
                  if (v === null) return null;
                  const bw = Math.min(18, step * 0.6);
                  const h = Math.max(0, y(0) - y(v));
                  return (
                    <rect
                      key={rounds[i]}
                      x={x(i) - bw / 2}
                      y={y(v)}
                      width={bw}
                      height={h}
                      rx={h > 4 ? 2 : 0}
                      className="fill-ink"
                      data-value={v}
                    >
                      <title>{`Round ${String(rounds[i])}: ${format(v)}`}</title>
                    </rect>
                  );
                })}
              {kind === "line" && (
                <>
                  <polyline
                    fill="none"
                    className="stroke-ink"
                    strokeWidth={2}
                    points={it.values
                      .map((v, i) => (v === null ? null : `${String(x(i))},${String(y(v))}`))
                      .filter((p): p is string => p !== null)
                      .join(" ")}
                  />
                  {it.values.map((v, i) =>
                    v === null ? null : (
                      <circle
                        key={rounds[i]}
                        cx={x(i)}
                        cy={y(v)}
                        r={4}
                        className={cn("fill-ink stroke-surface")}
                        strokeWidth={2}
                        data-value={v}
                      >
                        <title>{`Round ${String(rounds[i])}: ${format(v)}`}</title>
                      </circle>
                    ),
                  )}
                </>
              )}
            </svg>
          </li>
        ))}
      </ul>
    </figure>
  );
}
