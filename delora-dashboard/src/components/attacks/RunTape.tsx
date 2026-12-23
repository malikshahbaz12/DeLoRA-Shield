/**
 * The run's tape: every round of a run as one strip above the matrix of verdicts. Each column holds
 * a small round trace: one needle per client, as high as the score its verdict rests on. All rounds
 * share one scale and a client keeps its place, so a ring that joins or wakes up is seen as needles
 * that rise together, and the threshold runs through the strip as one line.
 *
 * The colours are the engine's verdicts, never the simulator's labels (ADR-006). With the ground
 * truth shown, the attackers are marked under the trace.
 */
import { memo, type MouseEvent } from "react";

import { formatNumber, formatScore } from "../../lib/format";
import { scoreField } from "../../lib/scoreFields";
import { VERDICTS } from "../../lib/verdicts";
import { linear } from "../charts/plot";
import { Mark2D } from "../spectral/Shapes2D";
import { scoreThreshold, tapeSentence, type AttackRound, type RunScore } from "./attackModel";

const HEIGHT = 108;
const TOP = 14;
const FLOOR = 90;
/** The line under the trace that marks the attackers. */
const MARKS = FLOOR + 6;
const SCALE_PX = 60;
/** A scale's label needs this much room above and below. */
const LABEL_PX = 13;
/** From this width of a client's place its needle carries the shape of the verdict. */
const HEAD_FROM = 9;
/** Below this width the needles touch and are drawn as one outline. */
const GAP_FROM = 3;

const spacing = (width: number, clients: number) => {
  const pad = Math.min(12, Math.max(3, width * 0.08));
  return { pad, step: (width - 2 * pad) / Math.max(1, clients) };
};
const onGrid = (y: number) => Math.round(y) + 0.5;

export interface PointedClient {
  client: string;
  /** The round of the cell or trace under the pointer; null for the client's name. */
  round: string | null;
}

/** The heading of the strip: what is drawn, its scale, and the client under the pointer. */
export function TapeScale({
  score,
  round,
  pointed,
}: {
  score: RunScore;
  /** The round whose threshold the scale names. */
  round: AttackRound;
  pointed: { client: string; value: number | null; round: string } | null;
}) {
  const y = linear(score.axis, FLOOR, TOP);
  const threshold = scoreThreshold(round);
  const mark = threshold === null ? null : onGrid(y(threshold));
  return (
    <span className="relative block text-left text-xs font-normal" style={{ height: HEIGHT }}>
      <span className="absolute top-2 right-16 left-4">
        <span className="block font-medium text-ink">{scoreField(score.key).label}</span>
        <span className="block text-ink-muted">
          {threshold !== null
            ? `threshold ${formatScore(threshold)}`
            : round.threshold === null
              ? "only measured, no threshold"
              : "threshold on the whole round"}
        </span>
      </span>
      {pointed !== null && (
        <span aria-hidden data-testid="tape-readout" className="absolute bottom-2 left-4 font-mono">
          <span className="font-medium text-ink">{pointed.client}</span>
          <span className="ml-2 text-ink tabular">{formatScore(pointed.value)}</span>
          <span className="block text-ink-muted">{pointed.round}</span>
        </span>
      )}
      <svg aria-hidden width={SCALE_PX} height={HEIGHT} className="absolute top-0 right-0">
        <line
          x1={SCALE_PX - 0.5}
          x2={SCALE_PX - 0.5}
          y1={TOP}
          y2={FLOOR}
          className="stroke-ink-subtle"
        />
        {score.axis.ticks.map((t) => {
          const at = onGrid(y(t));
          if (mark !== null && Math.abs(at - mark) < LABEL_PX) return null;
          return (
            <g key={t}>
              <line x1={SCALE_PX - 5} x2={SCALE_PX} y1={at} y2={at} className="stroke-ink-subtle" />
              <text
                x={SCALE_PX - 12}
                y={at}
                dy="0.32em"
                textAnchor="end"
                className="fill-ink-muted text-xs tabular"
              >
                {formatNumber(t, score.axis.decimals)}
              </text>
            </g>
          );
        })}
        {mark !== null && (
          <g>
            <path d={`M${String(SCALE_PX)} ${String(mark)}l-8 -4v8z`} className="fill-ink" />
            <text
              x={SCALE_PX - 12}
              y={mark}
              dy="0.32em"
              textAnchor="end"
              className="fill-ink text-xs font-medium tabular"
            >
              {formatScore(threshold)}
            </text>
          </g>
        )}
      </svg>
    </span>
  );
}

interface TraceProps {
  round: AttackRound;
  score: RunScore;
  width: number;
  /** The place of each client of the run. */
  places: ReadonlyMap<string, number>;
  showTruth: boolean;
}

/** The still part of a round's trace: it does not follow the pointer. */
const Needles = memo(function Needles({ round, score, width, places, showTruth }: TraceProps) {
  const { pad, step } = spacing(width, places.size);
  const y = linear(score.axis, FLOOR, TOP);
  const zero = Math.round(y(0));
  const apart = step >= GAP_FROM;
  return (
    <>
      {round.clients.map((c) => {
        const left = pad + (places.get(c.client_id) ?? 0) * step;
        const tip = c.score === null ? zero : y(c.score);
        const color = `var(${VERDICTS[c.verdict].cssVar})`;
        const thick = c.verdict === "ALLOW" ? 1.5 : 2.5;
        const bar = apart ? Math.min(thick, step * 0.6) : step;
        const attacker = showTruth && c.actual !== null && c.actual !== "honest";
        return (
          <g key={c.client_id}>
            <rect
              data-testid="tape-needle"
              data-client={c.client_id}
              data-verdict={c.verdict}
              data-value={c.score ?? undefined}
              x={apart ? left + (step - bar) / 2 : left}
              y={tip}
              width={bar}
              height={Math.max(0, zero - tip)}
              fill={color}
              shapeRendering={apart ? undefined : "crispEdges"}
            />
            {(step >= HEAD_FROM || c.score === null) && (
              <Mark2D
                verdict={c.verdict}
                x={left + step / 2}
                y={tip}
                r={Math.min(4, Math.max(2, step * 0.28))}
                fill={color}
                stroke="var(--ds-surface)"
              />
            )}
            {attacker && (
              <rect
                data-testid="tape-attacker"
                data-client={c.client_id}
                x={left + (apart ? 0.5 : 0)}
                y={MARKS}
                width={step - (apart ? 1 : 0)}
                height={3}
                className={c.attacking === false ? "fill-border-strong" : "fill-ink"}
                shapeRendering={apart ? undefined : "crispEdges"}
              />
            )}
          </g>
        );
      })}
    </>
  );
});

/** One round of the strip. The client named by `pointed` is marked in it. */
export function TapeRound({
  index,
  pointed,
  onPoint,
  ...trace
}: TraceProps & {
  index: number;
  pointed: string | null;
  onPoint: (client: string | null, round: string | null) => void;
}) {
  const { round, score, width, places } = trace;
  if (round.score_key !== score.key) {
    const why = round.clients.length === 0 ? "No verdict yet" : "Stage 1 did not run";
    return (
      <span
        title={why}
        className="flex items-end justify-center pb-4 text-xs font-normal text-ink-muted"
        style={{ height: HEIGHT }}
      >
        {width >= 132 ? why : "—"}
      </span>
    );
  }
  const { pad, step } = spacing(width, places.size);
  const y = linear(score.axis, FLOOR, TOP);
  const threshold = scoreThreshold(round);
  const place = pointed === null ? undefined : places.get(pointed);
  const cell = round.clients.find((c) => c.client_id === pointed);
  const x = place === undefined ? 0 : pad + (place + 0.5) * step;

  const follow = (e: MouseEvent<SVGSVGElement>) => {
    const from = e.currentTarget.getBoundingClientRect().left + pad;
    const id = [...places.keys()][Math.floor((e.clientX - from) / step)];
    const here = id !== undefined && round.clients.some((c) => c.client_id === id);
    onPoint(here ? id : null, here ? round.round_id : null);
  };

  return (
    <svg
      role="img"
      aria-label={tapeSentence(round)}
      data-testid="tape-round"
      width={width}
      height={HEIGHT}
      className="block"
      onMouseMove={follow}
      onMouseLeave={() => {
        onPoint(null, null);
      }}
    >
      {score.axis.ticks.map((t) => (
        <line
          key={t}
          x1={0}
          x2={width}
          y1={onGrid(y(t))}
          y2={onGrid(y(t))}
          className={t === 0 ? "stroke-ink-subtle" : "stroke-border"}
        />
      ))}
      {index > 0 && <line x1={0.5} x2={0.5} y1={TOP} y2={FLOOR} className="stroke-border" />}
      <Needles {...trace} />
      {threshold !== null && (
        <line
          data-testid="tape-threshold"
          x1={0}
          x2={width}
          y1={onGrid(y(threshold))}
          y2={onGrid(y(threshold))}
          strokeDasharray="6 4"
          strokeDashoffset={(index * width) % 10}
          className="stroke-ink"
        />
      )}
      {cell !== undefined && (
        <g data-testid="tape-cursor" data-client={cell.client_id}>
          <line x1={x} x2={x} y1={TOP - 8} y2={MARKS - 2} className="stroke-ink" />
          <Mark2D
            verdict={cell.verdict}
            x={x}
            y={cell.score === null ? y(0) : y(cell.score)}
            r={4.5}
            fill={`var(${VERDICTS[cell.verdict].cssVar})`}
            stroke="var(--ds-surface)"
          />
        </g>
      )}
    </svg>
  );
}
