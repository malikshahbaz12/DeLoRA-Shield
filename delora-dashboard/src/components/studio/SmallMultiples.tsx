/**
 * Small multiples (I-32 comparison): one small chart per arm, all on one shared y scale and the
 * same rounds on x, so the arms compare at a glance. One series per chart (no legend: the title
 * above it names it), drawn in ink; when one arm is the one to look for, the others turn grey. Every
 * mark has a hover title, and the same numbers are in the table above the charts. Bars for counts, a
 * line with markers for rates.
 */
import { cn } from "../../lib/cn";
import { fittingLabels } from "../charts/plot";
import { useWidth } from "../charts/useWidth";

export interface Multiple {
  id: string;
  title: string;
  /** One value per round; null: not measured in that round. */
  values: (number | null)[];
  /** The arm to look for: it keeps full ink and the others step back. */
  marked?: boolean;
}

interface Shared {
  label: string;
  rounds: readonly number[];
  /** The shared top of the y scale. */
  yMax: number;
  kind: "bar" | "line";
  format: (v: number) => string;
}

const H = 128;
const PAD = { right: 4, top: 10, bottom: 24 } as const;
const CHAR_PX = 6.6;

export function SmallMultiples({
  items,
  ...shared
}: Shared & {
  items: readonly Multiple[];
}) {
  return (
    <figure className="space-y-3" aria-label={shared.label}>
      <figcaption className="text-sm font-semibold">{shared.label}</figcaption>
      <ul
        className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 xl:grid-cols-4"
        data-testid="multiples"
      >
        {items.map((it) => {
          const quiet = it.marked !== true && items.some((x) => x.marked === true);
          return (
            <li key={it.id} className="min-w-0" data-marked={it.marked === true || undefined}>
              <p
                className={cn(
                  "mb-1 truncate text-xs",
                  quiet ? "text-ink-muted" : it.marked === true ? "font-semibold" : "font-medium",
                )}
                title={it.title}
              >
                {it.title}
              </p>
              <Plot item={it} quiet={quiet} {...shared} />
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

function Plot({
  item,
  quiet,
  label,
  rounds,
  yMax,
  kind,
  format,
}: Shared & { item: Multiple; quiet: boolean }) {
  const fill = quiet ? "fill-ink-subtle" : "fill-ink";
  const [box, width] = useWidth<HTMLDivElement>(240);
  const top = yMax > 0 ? yMax : 1;
  const left = Math.ceil(format(top).length * CHAR_PX) + 12;
  const floor = H - PAD.bottom;
  const step = (width - left - PAD.right) / Math.max(1, rounds.length);
  const y = (v: number) => floor - (v / top) * (floor - PAD.top);
  const x = (i: number) => left + (i + 0.5) * step;
  const xs = rounds.map((_, i) => x(i));
  const shown = fittingLabels(
    xs,
    rounds.map((r) => String(r).length * CHAR_PX),
    rounds.map((_, i) => i === 0 || i === rounds.length - 1),
  );
  const bar = Math.max(2, Math.min(24, step * 0.6));
  // An empty plot could be read as "no data": say that every round was measured and gave zero.
  const allZero = item.values.length > 0 && item.values.every((v) => v === 0);
  return (
    <div ref={box}>
      <svg
        width={width}
        height={H}
        role="img"
        aria-label={`${label}, ${item.title}`}
        data-ymax={top}
        className="block"
      >
        {[0, top].map((t) => (
          <g key={t}>
            <line
              x1={left}
              x2={width - PAD.right}
              y1={Math.round(y(t)) + 0.5}
              y2={Math.round(y(t)) + 0.5}
              className={t === 0 ? "stroke-ink-subtle" : "stroke-border"}
            />
            <text
              x={left - 8}
              y={y(t)}
              dy="0.32em"
              textAnchor="end"
              className="tabular fill-ink-muted text-xs"
            >
              {format(t)}
            </text>
          </g>
        ))}
        {rounds.map((r, i) =>
          shown[i] === true ? (
            <text
              key={r}
              x={x(i)}
              y={H - 6}
              textAnchor="middle"
              className="tabular fill-ink-muted text-xs"
            >
              {r}
            </text>
          ) : null,
        )}
        {allZero && (
          <text
            x={left + 8}
            y={floor - 10}
            className="fill-ink-muted text-xs"
          >{`${format(0)} in every round`}</text>
        )}
        {kind === "bar" &&
          item.values.map((v, i) =>
            v === null ? null : (
              <rect
                key={rounds[i]}
                x={Math.round(x(i) - bar / 2)}
                y={y(v)}
                width={bar}
                height={Math.max(0, floor - y(v))}
                className={cn("animate-fade", fill)}
                data-value={v}
              >
                <title>{`Round ${String(rounds[i])}: ${format(v)}`}</title>
              </rect>
            ),
          )}
        {kind === "line" && (
          <>
            <polyline
              fill="none"
              className={quiet ? "stroke-ink-subtle" : "stroke-ink"}
              strokeWidth={2}
              strokeLinejoin="round"
              points={item.values
                .map((v, i) => (v === null ? null : `${String(x(i))},${String(y(v))}`))
                .filter((p): p is string => p !== null)
                .join(" ")}
            />
            {item.values.map((v, i) =>
              v === null ? null : (
                <circle
                  key={rounds[i]}
                  cx={x(i)}
                  cy={y(v)}
                  r={4}
                  className={cn("animate-fade stroke-surface", fill)}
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
    </div>
  );
}
