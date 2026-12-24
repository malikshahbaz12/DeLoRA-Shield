/**
 * ScoreScale: one client's score on a ruler. The other clients of the round are the faint ticks,
 * the threshold is the dashed line with its set-point mark, and the client carries its verdict's
 * shape, so its place in the round and its distance to the threshold are seen at once.
 *
 *   <ScoreScale label="Projected peer score" value={0.291} others={[…]} threshold={0.285} verdict="QUARANTINE" />
 *
 * ScoreCell is the same ruler for a table cell: only the threshold and the client.
 */
import { cn } from "../../lib/cn";
import { formatNumber, formatScore } from "../../lib/format";
import { VERDICTS, type Verdict } from "../../lib/verdicts";
import { Mark2D } from "../spectral/Shapes2D";
import { axisFor, linear } from "./plot";
import { useWidth } from "./useWidth";

const PAD = 10;
const LINE = 30;

/** "3rd highest of 20", for scores that have no threshold. */
export function rankText(value: number, all: readonly number[]): string {
  const rank = all.filter((v) => v > value).length + 1;
  const last = rank % 100 >= 11 && rank % 100 <= 13 ? 0 : rank % 10;
  const suffix = { 1: "st", 2: "nd", 3: "rd" }[last] ?? "th";
  return `${rank === 1 ? "Highest" : `${String(rank)}${suffix} highest`} of ${String(all.length)}`;
}

export function ScoreScale({
  label,
  value,
  others,
  threshold = null,
  verdict,
}: {
  label: string;
  value: number;
  /** The same score of every client of the round, this one included. */
  others: readonly number[];
  threshold?: number | null;
  verdict: Verdict;
}) {
  const [box, width] = useWidth<HTMLDivElement>(400);
  const axis = axisFor([...others, value], {
    include: threshold === null ? [0] : [0, threshold],
    count: 5,
    headroom: 0.04,
  });
  const x = linear(axis, PAD, width - PAD);
  const at = (v: number) => Math.round(x(v)) + 0.5;
  const distance =
    threshold === null
      ? rankText(value, others)
      : `threshold ${formatScore(threshold)}, ${formatScore(Math.abs(value - threshold))} ${value > threshold ? "above" : "below"} it`;
  return (
    <div ref={box} data-testid="score-scale">
      <svg
        role="img"
        aria-label={`${label} ${formatScore(value)}: ${distance}. ${VERDICTS[verdict].label}.`}
        width={width}
        height={threshold === null ? LINE + 18 : LINE + 34}
        viewBox={`0 ${threshold === null ? "12" : "-4"} ${String(width)} ${String(threshold === null ? LINE + 18 : LINE + 34)}`}
        className="block"
      >
        {others.map((v, i) => (
          <line
            key={i}
            x1={at(v)}
            x2={at(v)}
            y1={LINE - 8}
            y2={LINE}
            className="stroke-ink-subtle"
          />
        ))}
        <line
          x1={PAD}
          x2={width - PAD}
          y1={LINE + 0.5}
          y2={LINE + 0.5}
          className="stroke-ink-subtle"
        />
        {axis.ticks.map((t) => (
          <g key={t}>
            <line x1={at(t)} x2={at(t)} y1={LINE} y2={LINE + 4} className="stroke-ink-subtle" />
            <text
              x={at(t)}
              y={LINE + 17}
              textAnchor="middle"
              className="tabular fill-ink-muted text-xs"
            >
              {formatNumber(t, axis.decimals)}
            </text>
          </g>
        ))}
        {threshold !== null && (
          <g>
            <line
              x1={at(threshold)}
              x2={at(threshold)}
              y1={4}
              y2={LINE + 6}
              strokeWidth={2}
              className="stroke-ink"
            />
            <text
              x={at(threshold) + (at(threshold) > width / 2 ? -8 : 8)}
              y={11}
              textAnchor={at(threshold) > width / 2 ? "end" : "start"}
              className="tabular fill-ink text-xs font-medium"
            >
              threshold {formatScore(threshold)}
            </text>
          </g>
        )}
        <Mark2D
          verdict={verdict}
          x={at(value)}
          y={LINE - 5}
          r={5.5}
          fill={`var(${VERDICTS[verdict].cssVar})`}
          stroke="var(--ds-surface)"
        />
      </svg>
    </div>
  );
}

/** A bar on a line from zero to `max`, with the threshold as a tick. For table cells. */
export function Ruler({
  value,
  max,
  threshold = null,
  color,
  className,
}: {
  value: number | null;
  max: number;
  threshold?: number | null;
  /** A verdict's colour, or a neutral one for a rate. */
  color: string;
  className?: string;
}) {
  const at = (v: number) => `${String(Math.min(100, Math.max(0, (v / (max || 1)) * 100)))}%`;
  return (
    <span aria-hidden className={cn("relative h-3 border-b border-border-strong", className)}>
      {value !== null && (
        <span
          className="absolute bottom-0 left-0 h-1.5"
          style={{ width: at(value), backgroundColor: color }}
        />
      )}
      {threshold !== null && (
        <span
          className="absolute -bottom-px h-3 border-l border-ink"
          style={{ left: at(threshold) }}
        />
      )}
    </span>
  );
}

/** A row's piece of the firewall's line, with the score as a bar that is cut by it. */
export function LineRuler({
  value,
  max,
  threshold,
  verdict,
  className,
}: {
  value: number | null;
  max: number;
  threshold: number | null;
  verdict: Verdict;
  className?: string;
}) {
  const pct = (v: number) => Math.min(100, Math.max(0, (v / (max || 1)) * 100));
  const at = (v: number) => `${String(pct(v))}%`;
  const over = value !== null && threshold !== null && value > threshold;
  const color = `var(${VERDICTS[verdict].cssVar})`;
  return (
    <span aria-hidden className={cn("relative h-2", className)}>
      {value !== null && (
        <span
          className="absolute inset-y-0 left-0 bg-border-strong"
          style={{
            width: at(over ? threshold : value),
            ...(threshold === null && verdict !== "ALLOW" ? { backgroundColor: color } : {}),
          }}
        />
      )}
      {over && (
        <span
          className="absolute inset-y-0"
          style={{
            left: at(threshold),
            width: `${String(pct(value) - pct(threshold))}%`,
            backgroundColor: color,
          }}
        />
      )}
      {threshold !== null && (
        <span className="absolute -inset-y-4 -ml-px w-0.5 bg-ink" style={{ left: at(threshold) }} />
      )}
    </span>
  );
}

/** A table cell's score with a small ruler under one shared scale, so rows compare by eye. */
export function ScoreCell({
  value,
  threshold,
  max,
  verdict,
  wide = false,
  lineOnly = false,
}: {
  value: number | null;
  threshold: number | null;
  /** The end of the scale, the same for every row. */
  max: number;
  verdict: Verdict;
  /** The ruler takes the cell's spare width. */
  wide?: boolean;
  lineOnly?: boolean;
}) {
  return (
    <span className="flex items-center justify-end gap-3">
      <LineRuler
        value={value}
        max={max}
        threshold={threshold}
        verdict={verdict}
        className={
          wide ? "min-w-24 flex-1" : "hidden w-16 shrink-0 lg:block min-[1400px]:w-18 2xl:w-40"
        }
      />
      <span className="w-12">{lineOnly ? null : formatScore(value)}</span>
    </span>
  );
}
