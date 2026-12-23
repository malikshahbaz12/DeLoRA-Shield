/**
 * RoundTrace: a whole round in one look. One needle per client, as high as the score its verdict
 * rests on, with the round's threshold drawn across and the verdict's shape and colour at the tip.
 * Clients keep the order of their ids, so the same client stands at the same place in every round.
 *
 * When the threshold is on a statistic of the whole round (decision rule v1) no line is drawn and
 * the sentence below says so. Every value comes from the round's records; the verdict is the
 * engine's, never the simulator's labels (ADR-006).
 *
 * Keyboard: the trace is one tab stop; Left and Right move between clients, Home and End jump, and
 * Enter opens the client.
 */
import { useRef, useState, type KeyboardEvent } from "react";

import type { ClientRow, Schemas } from "../../api/client";
import { formatNumber, formatScore } from "../../lib/format";
import { scoreField } from "../../lib/scoreFields";
import { VERDICTS } from "../../lib/verdicts";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { VerdictBadge } from "../shared/VerdictBadge";
import { Mark2D } from "../spectral/Shapes2D";
import { ChartTable } from "./ChartTable";
import { axisFor, fittingLabels, linear, shortNames } from "./plot";
import { GLIDE, placed, Readout, ReadoutRow, ScaleLine, ThresholdLine, YScale } from "./PlotParts";
import { statisticFor, thresholdFacts, traceData, type TraceDatum } from "./statistic";
import { useWidth } from "./useWidth";

type RoundResult = Schemas["RoundResult"];

const LEFT = 52;
const RIGHT_WITH_THRESHOLD = 104;
const RIGHT = 16;
const TOP = 16;
const FOOT = 28;
/** Width of one 12 px mono character. */
const CHAR_PX = 7.3;

/** "0.116 above the threshold", or null without one. */
export function standing(value: number | null, threshold: number | null): string | null {
  if (value === null || threshold === null) return null;
  const d = value - threshold;
  return d > 0
    ? `${formatScore(d)} above the threshold`
    : `${formatScore(Math.abs(d))} below the threshold`;
}

/** The sentence under the trace. */
export function traceSentence(
  data: readonly TraceDatum[],
  result: RoundResult,
  perClient: boolean,
): string {
  const t = result.threshold;
  if (t === null) return "No threshold recorded for this round.";
  if (!perClient)
    return `The recorded threshold is on ${t.statistic}, a statistic of the whole round, so no line is drawn per client.`;
  const f = thresholdFacts(data, t.value);
  const above = `${String(f.above)} of ${String(f.scored)} scored clients are above the threshold.`;
  return f.closest === null
    ? above
    : `${above} Closest below it: ${f.closest.client_id}, by ${formatScore(f.closest.distance)}.`;
}

export interface RoundTraceProps extends ChartPlacement {
  result: RoundResult;
  clients: readonly ClientRow[];
  source: Provenance;
  onSelect: (id: string) => void;
  selectedId?: string | null;
  height?: number;
  title?: string;
}

export function RoundTrace({
  result,
  clients,
  source,
  onSelect,
  selectedId = null,
  height = 232,
  title,
  ...placement
}: RoundTraceProps) {
  const { key, perClient } = statisticFor(result, clients);
  if (key === null)
    return <p className="text-sm text-ink-muted">No client of this round has a score.</p>;
  const field = scoreField(key);
  const data = traceData(clients, key);
  const threshold = perClient ? (result.threshold?.value ?? null) : null;
  return (
    <ChartFrame
      title={title ?? `${field.label} of every client`}
      units={field.brief}
      source={source}
      caption={traceSentence(data, result, perClient)}
      {...placement}
      table={
        <ChartTable
          caption={`${field.label} by client`}
          columns={[
            { key: "client", label: "Client", mono: true },
            { key: "verdict", label: "Verdict" },
            { key: "score", label: field.label, numeric: true },
            ...(threshold === null
              ? []
              : [{ key: "distance", label: "From the threshold", numeric: true }]),
          ]}
          rows={data.map((d) => ({
            key: d.client_id,
            cells: [
              d.client_id,
              VERDICTS[d.verdict].label,
              formatScore(d.value),
              d.value === null || threshold === null
                ? "—"
                : `${d.value > threshold ? "+" : "−"}${formatScore(Math.abs(d.value - threshold))}`,
            ],
          }))}
        />
      }
    >
      <TracePlot
        data={data}
        scoreLabel={field.label}
        threshold={threshold}
        method={result.threshold?.method}
        height={height}
        selectedId={selectedId}
        onSelect={onSelect}
      />
    </ChartFrame>
  );
}

function TracePlot({
  data,
  scoreLabel,
  threshold,
  method,
  height,
  selectedId,
  onSelect,
}: {
  data: readonly TraceDatum[];
  scoreLabel: string;
  threshold: number | null;
  method: string | undefined;
  height: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const [box, width] = useWidth<HTMLDivElement>(720);
  const marks = useRef<(SVGGElement | null)[]>([]);
  const [active, setActive] = useState(0);
  const [shown, setShown] = useState<number | null>(null);

  const right = width - (threshold === null ? RIGHT : RIGHT_WITH_THRESHOLD);
  const floor = height - FOOT;
  const axis = axisFor(
    data.flatMap((d) => (d.value === null ? [] : [d.value])),
    { include: threshold === null ? [0] : [0, threshold], count: 4 },
  );
  const y = linear(axis, floor, TOP);
  const zero = Math.round(y(0)) + 0.5;
  const step = (right - LEFT) / Math.max(1, data.length);
  const xs = data.map((_, i) => Math.round(LEFT + (i + 0.5) * step));
  const over = data.map((d) => threshold !== null && d.value !== null && d.value > threshold);
  const { prefix, names } = shortNames(data.map((d) => d.client_id));
  const labelled = fittingLabels(
    xs,
    names.map((n) => n.length * CHAR_PX),
    over,
  );
  const readout = shown === null ? undefined : data[shown];

  const move = (to: number) => {
    const i = Math.max(0, Math.min(data.length - 1, to));
    setActive(i);
    marks.current[i]?.focus();
  };
  const onKeyDown = (e: KeyboardEvent, i: number) => {
    if (e.key === "ArrowRight") move(i + 1);
    else if (e.key === "ArrowLeft") move(i - 1);
    else if (e.key === "Home") move(0);
    else if (e.key === "End") move(data.length - 1);
    else if (e.key === "Enter" || e.key === " ") onSelect(data[i]?.client_id ?? "");
    else return;
    e.preventDefault();
  };

  return (
    <div
      ref={box}
      className="relative"
      data-testid="round-trace"
      data-bars={data.filter((d) => d.value !== null).length}
    >
      <svg
        width={width}
        height={height}
        role="group"
        aria-label={`${scoreLabel} of ${String(data.length)} clients. Left and Right move between them.`}
        className="block"
      >
        <YScale axis={axis} y={y} left={LEFT} right={right} format={formatNumber} />
        <ScaleLine x={LEFT} top={TOP} bottom={floor} />
        <line x1={LEFT} x2={right} y1={zero} y2={zero} className="stroke-ink-subtle" />
        {threshold !== null && (
          <ThresholdLine
            y={y(threshold)}
            left={LEFT}
            right={right}
            label={`threshold ${formatScore(threshold)}`}
            note={method}
          />
        )}
        {prefix !== "" && (
          <text
            aria-hidden
            x={LEFT - 12}
            y={height - 8}
            textAnchor="end"
            className="fill-ink-muted text-xs"
          >
            {prefix.replace(/[-_ ]+$/, "")}
          </text>
        )}
        {data.map((d, i) => {
          const x = xs[i] ?? 0;
          const tip = d.value === null ? zero : y(d.value);
          const color = `var(${VERDICTS[d.verdict].cssVar})`;
          const selected = d.client_id === selectedId;
          const where = standing(d.value, threshold);
          const strong = over[i] === true || selected || shown === i;
          return (
            <g
              key={d.client_id}
              ref={(el) => {
                marks.current[i] = el;
              }}
              role="button"
              tabIndex={i === active ? 0 : -1}
              aria-label={`${scoreLabel} of ${d.client_id}: ${d.value === null ? "not scored" : formatScore(d.value)}${where === null ? "" : `, ${where}`}. ${VERDICTS[d.verdict].label}.`}
              aria-pressed={selected}
              data-verdict={d.verdict}
              data-value={d.value ?? undefined}
              className="cursor-pointer"
              onClick={() => {
                setActive(i);
                onSelect(d.client_id);
              }}
              onKeyDown={(e) => {
                onKeyDown(e, i);
              }}
              onMouseEnter={() => {
                setShown(i);
              }}
              onMouseLeave={() => {
                setShown(null);
              }}
              onFocus={() => {
                setActive(i);
                setShown(i);
              }}
              onBlur={() => {
                setShown(null);
              }}
            >
              {/* The whole column answers to the pointer, not only the thin needle. */}
              <rect
                x={x - step / 2}
                y={TOP - 8}
                width={step}
                height={height - TOP + 8}
                className={shown === i ? "fill-surface-sunken" : "fill-transparent"}
                opacity={0.6}
              />
              <line
                y2={-1}
                stroke={color}
                strokeWidth={over[i] === true ? 2.5 : 1.5}
                className={GLIDE}
                style={placed(x, zero, zero - tip)}
              />
              <g className={GLIDE} style={placed(x, tip)}>
                {selected && <circle r={9} fill="none" strokeWidth={2} className="stroke-accent" />}
                <Mark2D
                  verdict={d.verdict}
                  x={0}
                  y={0}
                  r={over[i] === true ? 5 : 4}
                  fill={color}
                  stroke="var(--ds-surface)"
                />
              </g>
              {(labelled[i] === true || selected || shown === i) && (
                <text
                  x={x}
                  y={height - 8}
                  textAnchor="middle"
                  className={
                    strong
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
      </svg>
      {readout !== undefined && shown !== null && (
        <Readout x={xs[shown] ?? 0} y={TOP} width={width}>
          <span className="mb-1 flex items-center justify-between gap-4">
            <span className="font-mono text-sm font-medium">{readout.client_id}</span>
            <VerdictBadge verdict={readout.verdict} size="sm" />
          </span>
          <ReadoutRow
            name={scoreLabel}
            value={readout.value === null ? "not scored" : formatScore(readout.value)}
          />
          {standing(readout.value, threshold) !== null && (
            <span className="block text-xs text-ink-muted">
              {standing(readout.value, threshold)}
            </span>
          )}
        </Readout>
      )}
    </div>
  );
}
