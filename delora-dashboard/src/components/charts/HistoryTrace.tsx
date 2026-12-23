/**
 * HistoryTrace: one client over the rounds of a run. One mark per round with the verdict's shape
 * and colour, as high as the score that round compared with its threshold; the dashed line is the
 * threshold of each round. The table under it has the values.
 */
import type { Schemas } from "../../api/client";
import { formatNumber, formatScore, plural } from "../../lib/format";
import { VERDICTS, VERDICT_ORDER } from "../../lib/verdicts";
import { Mark2D } from "../spectral/Shapes2D";
import { axisFor, fittingLabels, linear, shortNames } from "./plot";
import { useWidth } from "./useWidth";

type Round = Schemas["ClientHistory"]["items"][number];

const HEIGHT = 112;
const LEFT = 36;
/** Room for the threshold's label. */
const RIGHT = 108;
const TOP = 14;
const FOOT = 24;
/** A round takes at most this much room, so two rounds do not stand at the two ends. */
const MAX_STEP = 56;
const CHAR_PX = 7.3;

/** The score a round compared with its threshold; null when the client was not scored. */
export function historyScore(h: Round): number | null {
  const statistic = h.threshold_statistic ?? null;
  if (statistic === null) return null;
  return (h.scores as Record<string, number | undefined>)[statistic] ?? null;
}

/** "5 rounds: allowed in 3, quarantined in 2". */
export function historySentence(rounds: readonly Round[]): string {
  const counts = VERDICT_ORDER.flatMap((v) => {
    const n = rounds.filter((h) => h.verdict === v).length;
    return n === 0 ? [] : [`${VERDICTS[v].label.toLowerCase()} in ${String(n)}`];
  });
  return `${plural(rounds.length, "round")}: ${counts.join(", ")}`;
}

export function HistoryTrace({
  rounds,
  currentRound,
}: {
  rounds: readonly Round[];
  currentRound: string | null;
}) {
  const [box, width] = useWidth<HTMLDivElement>(440);
  const values = rounds.map(historyScore);
  const known = [...values, ...rounds.map((h) => h.threshold ?? null)].flatMap((v) =>
    v === null ? [] : [v],
  );
  const axis = axisFor(known, { count: 3 });
  const floor = HEIGHT - FOOT;
  const y = linear(axis, floor, TOP);
  const at = (v: number) => Math.round(y(v)) + 0.5;
  const step = Math.min(MAX_STEP, (width - LEFT - RIGHT) / rounds.length);
  const right = LEFT + step * rounds.length;
  const latest = rounds.at(-1)?.threshold ?? null;
  const xs = rounds.map((_, i) => Math.round(LEFT + (i + 0.5) * step));
  const { names } = shortNames(rounds.map((h) => h.round_id));
  const labelled = fittingLabels(
    xs,
    names.map((n) => n.length * CHAR_PX),
    rounds.map((h) => h.round_id === currentRound),
  );
  return (
    <div ref={box} className="mb-3">
      <svg
        role="img"
        aria-label={historySentence(rounds)}
        width={width}
        height={HEIGHT}
        className="block"
      >
        {axis.ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={right} y1={at(t)} y2={at(t)} className="stroke-border" />
            <text
              x={LEFT - 8}
              y={at(t)}
              dy="0.32em"
              textAnchor="end"
              className="tabular fill-ink-muted text-xs"
            >
              {formatNumber(t, axis.decimals)}
            </text>
          </g>
        ))}
        {rounds.map((h, i) => {
          const x = xs[i] ?? 0;
          const value = values[i] ?? null;
          const color = `var(${VERDICTS[h.verdict].cssVar})`;
          const threshold = h.threshold ?? null;
          const current = h.round_id === currentRound;
          return (
            <g
              key={h.round_id}
              data-testid="history-mark"
              data-verdict={h.verdict}
              data-value={value ?? undefined}
            >
              <title>
                {`${h.round_id}: ${VERDICTS[h.verdict].label}, ${value === null ? "not scored" : formatScore(value)}${threshold === null ? "" : `, threshold ${formatScore(threshold)}`}`}
              </title>
              <rect
                x={x - step / 2}
                y={TOP - 8}
                width={step}
                height={HEIGHT - TOP + 8}
                className={current ? "fill-surface-sunken" : "fill-transparent"}
              />
              {threshold !== null && (
                <line
                  x1={x - step / 2}
                  x2={x + step / 2}
                  y1={at(threshold)}
                  y2={at(threshold)}
                  strokeDasharray="4 3"
                  className="stroke-ink"
                />
              )}
              <line x1={x} x2={x} y1={at(0)} y2={y(value ?? 0)} stroke={color} strokeWidth={2} />
              <Mark2D
                verdict={h.verdict}
                x={x}
                y={y(value ?? 0)}
                r={5}
                fill={color}
                stroke="var(--ds-surface)"
              />
              {labelled[i] === true && (
                <text
                  x={x}
                  y={HEIGHT - 7}
                  textAnchor="middle"
                  className={
                    current
                      ? "fill-ink font-mono text-xs font-medium"
                      : "fill-ink-muted font-mono text-xs"
                  }
                >
                  {names[i]}
                </text>
              )}
            </g>
          );
        })}
        <line x1={LEFT} x2={right} y1={at(0)} y2={at(0)} className="stroke-ink-subtle" />
        {latest !== null && (
          <text
            x={right + 8}
            y={at(latest)}
            dy="0.32em"
            className="tabular fill-ink text-xs font-medium"
          >
            threshold {formatScore(latest)}
          </text>
        )}
      </svg>
    </div>
  );
}
