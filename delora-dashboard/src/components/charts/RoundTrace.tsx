/**
 * RoundTrace: a whole round in one look. One needle per client, as high as the score its verdict
 * rests on, with the round's threshold drawn across and the verdict's shape and colour at the tip.
 * Clients keep the order of their ids, so the same client stands at the same place in every round.
 *
 * When the threshold is on a statistic of the whole round (decision rule v1) no line is drawn and
 * the sentence below says so. Every value comes from the round's records; the verdict is the
 * engine's, never the simulator's labels (ADR-006).
 *
 * With `scores` the needles above the threshold carry their value, where it touches neither another
 * value nor a higher needle beside it.
 * `pointedId` and `onPoint` tie the trace to another chart of the same clients: the client under
 * the pointer in one is marked in the other.
 *
 * Keyboard: the trace is one tab stop; Left and Right move between clients, Home and End jump, and
 * Enter opens the client.
 */
import { Fragment, useRef, useState, type KeyboardEvent } from "react";

import type { ClientRow, Schemas } from "../../api/client";
import { formatNumber, formatScore } from "../../lib/format";
import { scoreField, scoreName } from "../../lib/scoreFields";
import { cn } from "../../lib/cn";
import { VERDICTS } from "../../lib/verdicts";
import { Display } from "../../design/primitives/Display";
import { ChartFrame, type ChartPlacement } from "../shared/ChartFrame";
import type { Provenance } from "../shared/ProvenanceTooltip";
import { VerdictBadge } from "../shared/VerdictBadge";
import { Mark2D } from "../spectral/Shapes2D";
import { ChartTable } from "./ChartTable";
import { axisFor, fittingLabels, linear, shortNames, standsClear } from "./plot";
import { FirewallLine, GLIDE, placed, Readout, ReadoutRow, YScale } from "./PlotParts";
import { noThreshold, statisticFor, thresholdFacts, traceData, type TraceDatum } from "./statistic";
import { useWidth } from "./useWidth";

type RoundResult = Schemas["RoundResult"];

const INSET = {
  panel: { left: 44, right: 16, rightWithLine: 132, top: 28 },
  display: { left: 72, right: 24, rightWithLine: 148, top: 36 },
  /** A display on a phone: the bars get the room, and the method of the threshold is left out. */
  phone: { left: 48, right: 16, rightWithLine: 84, top: 36 },
} as const;
const GAUGE = 224;
const GAUGE_PHONE = 136;
const PHONE = 480;
const FOOT = 28;

function barParts(d: TraceDatum, threshold: number | null): { under: number; over: number } {
  const v = d.value ?? 0;
  if (threshold !== null && v > threshold) return { under: threshold, over: v };
  return { under: v, over: v };
}
/** Width of one 12 px mono character. */
const CHAR_PX = 7.3;
/** Width of a score of three decimals in the interface typeface, and the room between two. */
const SCORE_PX = 32;
const SCORE_GAP = 4;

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
  display?: { label: string; gauge: boolean },
): string {
  const t = result.threshold;
  if (t === null)
    return result.measured_only == null
      ? "No threshold recorded for this round."
      : noThreshold(result);
  if (!perClient)
    return `The threshold is on the ${scoreName(t.statistic)}, a statistic of the whole round, so ${
      display?.gauge === true ? "it stands beside the clients" : "no line is drawn per client"
    }.`;
  const f = thresholdFacts(data, t.value);
  if (display !== undefined) {
    const every = `${display.label} of every client.`;
    return f.closest === null
      ? every
      : `${every} Closest below the threshold: ${f.closest.client_id}, by ${formatScore(f.closest.distance)}.`;
  }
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
  /** Write the score over every needle above the threshold. */
  scores?: boolean;
  /** The client the reader points at in another chart. */
  pointedId?: string | null;
  onPoint?: ((id: string | null) => void) | undefined;
}

export function RoundTrace({
  result,
  clients,
  source,
  onSelect,
  selectedId = null,
  height = 232,
  title,
  scores = false,
  pointedId = null,
  onPoint,
  ...placement
}: RoundTraceProps) {
  const { key, perClient } = statisticFor(result, clients);
  if (key === null) {
    const none = "No client of this round has a score.";
    return placement.display === undefined ? (
      <p className="text-sm text-ink-muted">{none}</p>
    ) : (
      <Display title={placement.display.title} foot={placement.display.foot}>
        <p className="px-6 pt-4 pb-6 text-base text-ink-muted">{none}</p>
      </Display>
    );
  }
  const field = scoreField(key);
  const data = traceData(clients, key);
  const threshold = perClient ? (result.threshold?.value ?? null) : null;
  const onDisplay = placement.display !== undefined;
  const whole =
    onDisplay && result.threshold?.statistic === "spectral_ratio" && result.spectral_ratio != null
      ? { value: result.spectral_ratio, threshold: result.threshold.value }
      : null;
  return (
    <ChartFrame
      title={title ?? `${field.label} of every client`}
      units={field.brief}
      source={source}
      caption={traceSentence(
        data,
        result,
        perClient,
        onDisplay ? { label: field.label, gauge: whole !== null } : undefined,
      )}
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
        onDisplay={onDisplay}
        whole={whole}
        height={height}
        selectedId={selectedId}
        onSelect={onSelect}
        scores={scores}
        pointedId={pointedId}
        onPoint={onPoint}
      />
    </ChartFrame>
  );
}

/**
 * The round's own bar, for a rule that holds the whole round against the threshold. It stands on the
 * scale of the clients beside it, so equal heights are equal numbers.
 */
function RoundGauge({
  x,
  width,
  top,
  floor,
  y,
  whole,
  method,
}: {
  x: number;
  width: number;
  y: (v: number) => number;
  top: number;
  floor: number;
  whole: { value: number; threshold: number };
  method: string | undefined;
}) {
  const zero = Math.round(y(0)) + 0.5;
  const line = y(Math.min(whole.value, whole.threshold));
  const phone = width < GAUGE;
  const centre = x + (phone ? 40 : 54);
  const half = phone ? 14 : 22;
  return (
    <g data-testid="round-gauge">
      <line x1={x + 0.5} x2={x + 0.5} y1={top - 12} y2={floor + 20} className="stroke-border" />
      <rect
        x={centre - half}
        y={line}
        width={2 * half}
        height={zero - line}
        className="fill-border-strong"
      />
      {whole.value > whole.threshold && (
        <rect
          x={centre - half}
          y={y(whole.value)}
          width={2 * half}
          height={line - y(whole.value)}
          className="fill-ink"
        />
      )}
      <line x1={x + 16} x2={centre + half + 20} y1={zero} y2={zero} className="stroke-ink-subtle" />
      <FirewallLine
        y={y(whole.threshold)}
        from={x + 16}
        to={x + width}
        labelX={centre + half + (phone ? 14 : 32)}
        value={formatScore(whole.threshold)}
        note={phone ? undefined : method}
        large
      />
      <text
        x={phone ? x + 16 : centre}
        y={floor + 20}
        textAnchor={phone ? "start" : "middle"}
        className="fill-ink text-xs font-medium"
      >
        {`The round ${formatScore(whole.value)}`}
      </text>
    </g>
  );
}

function TracePlot({
  data,
  scoreLabel,
  threshold,
  method,
  onDisplay,
  whole,
  height,
  selectedId,
  onSelect,
  scores,
  pointedId,
  onPoint,
}: {
  data: readonly TraceDatum[];
  scoreLabel: string;
  threshold: number | null;
  method: string | undefined;
  onDisplay: boolean;
  whole: { value: number; threshold: number } | null;
  height: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
  scores: boolean;
  pointedId: string | null;
  onPoint: ((id: string | null) => void) | undefined;
}) {
  const [box, width] = useWidth<HTMLDivElement>(720);
  const marks = useRef<(SVGGElement | null)[]>([]);
  const [active, setActive] = useState(0);
  const [shown, setShown] = useState<number | null>(null);

  const phone = onDisplay && width < PHONE;
  const inset = phone ? INSET.phone : onDisplay ? INSET.display : INSET.panel;
  const gaugeWidth = phone ? GAUGE_PHONE : GAUGE;
  const gauge = whole === null ? 0 : gaugeWidth;
  const LEFT = inset.left;
  const TOP = inset.top;
  const right = width - (threshold === null ? inset.right : inset.rightWithLine) - gauge;
  const floor = height - FOOT;
  const top = scores ? TOP + 8 : TOP;
  const axis = axisFor(
    data.flatMap((d) => (d.value === null ? [] : [d.value])),
    {
      include: [
        0,
        ...(threshold === null ? [] : [threshold]),
        ...(whole === null ? [] : [whole.value, whole.threshold]),
      ],
      count: 4,
    },
  );
  const y = linear(axis, floor, top);
  const zero = Math.round(y(0)) + 0.5;
  const step = (right - LEFT) / Math.max(1, data.length);
  const xs = data.map((_, i) => Math.round(LEFT + (i + 0.5) * step));
  const bar = Math.max(3, Math.min(onDisplay ? 28 : 18, Math.round(step * 0.56)));
  const r = Math.max(2.5, Math.min(onDisplay ? 6 : 5, step * 0.28));
  const lift = r + (step < 20 ? 3 : 6);
  const over = data.map((d) => threshold !== null && d.value !== null && d.value > threshold);
  const { prefix, names } = shortNames(data.map((d) => d.client_id));
  const labelled = fittingLabels(
    xs,
    names.map((n) => n.length * CHAR_PX),
    over,
  );
  /** Where a client's mark stands: over its needle, or in it. */
  const markOf = (d: TraceDatum, i: number) => {
    const tip = d.value === null ? zero : y(d.value);
    const above = Math.min(tip, zero) - lift;
    // A mark over the line would say "stopped": who passed just under it has it in the bar.
    const crosses = threshold !== null && over[i] !== true && above - r < y(threshold) + 2;
    return crosses ? tip + r + 4 : above;
  };
  const tops = data.map((d, i) =>
    d.value === null ? null : Math.min(y(d.value), markOf(d, i) - r),
  );
  const high = data.flatMap((_, i) =>
    over[i] === true && standsClear(i, xs, tops, SCORE_PX, Math.max(bar / 2, r)) ? [i] : [],
  );
  const fits = fittingLabels(
    high.map((i) => xs[i] ?? 0),
    high.map(() => SCORE_PX),
    [],
    SCORE_GAP,
  );
  // On a phone a score would lie on its neighbour's mark; the table and the readout have it.
  const valued = new Set(scores && !phone ? high.filter((_, k) => fits[k]) : []);
  const readout = shown === null ? undefined : data[shown];
  const point = (i: number | null) => {
    setShown(i);
    onPoint?.(i === null ? null : (data[i]?.client_id ?? null));
  };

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
          const excluded = d.verdict !== "ALLOW";
          const color = excluded ? `var(${VERDICTS[d.verdict].cssVar})` : "var(--ds-ink-subtle)";
          const part = barParts(d, threshold);
          const line = y(part.under);
          const from = threshold === null ? zero : line;
          const markAt = markOf(d, i);
          const selected = d.client_id === selectedId;
          const where = standing(d.value, threshold);
          const pointed = shown === i || (shown === null && d.client_id === pointedId);
          const strong = over[i] === true || selected || pointed;
          return (
            <Fragment key={d.client_id}>
              <g
                ref={(el) => {
                  marks.current[i] = el;
                }}
                role="button"
                tabIndex={i === active ? 0 : -1}
                aria-label={`${scoreLabel} of ${d.client_id}: ${d.value === null ? "not scored" : formatScore(d.value)}${where === null ? "" : `, ${where}`}. ${VERDICTS[d.verdict].label}.`}
                aria-pressed={selected}
                data-verdict={d.verdict}
                data-value={d.value ?? undefined}
                data-pointed={pointed || undefined}
                className="cursor-pointer"
                onClick={() => {
                  setActive(i);
                  onSelect(d.client_id);
                }}
                onKeyDown={(e) => {
                  onKeyDown(e, i);
                }}
                onMouseEnter={() => {
                  point(i);
                }}
                onMouseLeave={() => {
                  point(null);
                }}
                onFocus={() => {
                  setActive(i);
                  point(i);
                }}
                onBlur={() => {
                  point(null);
                }}
              >
                {/* The whole column answers to the pointer, not only the thin needle. */}
                <rect
                  x={x - step / 2}
                  y={TOP - 8}
                  width={step}
                  height={height - TOP + 8}
                  className={pointed || selected ? "fill-surface-sunken" : "fill-transparent"}
                />
                {d.value !== null && (
                  <rect
                    x={-bar / 2}
                    y={-1}
                    width={bar}
                    height={1}
                    className={cn(GLIDE, "fill-border-strong")}
                    style={placed(x, Math.max(zero, line), Math.abs(zero - line))}
                  />
                )}
                {d.value !== null && (over[i] === true || (threshold === null && excluded)) && (
                  <rect
                    x={-bar / 2}
                    y={-1}
                    width={bar}
                    height={1}
                    fill={color}
                    className={GLIDE}
                    style={placed(x, Math.max(from, tip), Math.abs(from - tip))}
                  />
                )}
                <g className={GLIDE} style={placed(x, markAt)}>
                  {selected && (
                    <circle r={r + 5} fill="none" strokeWidth={2} className="stroke-accent" />
                  )}
                  <Mark2D
                    verdict={d.verdict}
                    x={0}
                    y={0}
                    r={excluded ? r : Math.max(2, r * 0.6)}
                    fill={color}
                    stroke="var(--ds-surface)"
                  />
                </g>
                {(labelled[i] === true || selected || pointed) && (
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
              {/* Beside the button, not in it: the button's own name already says the score. */}
              {valued.has(i) && (
                <g
                  aria-hidden
                  className={cn(GLIDE, "pointer-events-none")}
                  style={placed(x, markAt)}
                >
                  <text
                    y={-r - 5}
                    textAnchor="middle"
                    paintOrder="stroke"
                    strokeWidth={3}
                    className="tabular fill-ink stroke-surface text-xs font-medium"
                    data-testid="needle-score"
                    data-client={d.client_id}
                  >
                    {formatScore(d.value)}
                  </text>
                </g>
              )}
            </Fragment>
          );
        })}
        <line
          x1={LEFT}
          x2={right}
          y1={zero}
          y2={zero}
          className="pointer-events-none stroke-ink-subtle"
        />
        {threshold !== null && (
          <g className="pointer-events-none">
            <FirewallLine
              y={y(threshold)}
              from={onDisplay ? 0 : LEFT}
              to={onDisplay ? width : width - 8}
              labelX={right + 16}
              value={formatScore(threshold)}
              note={phone ? undefined : method}
              large={onDisplay}
            />
          </g>
        )}
        {whole !== null && (
          <RoundGauge
            y={y}
            x={width - gaugeWidth}
            width={gaugeWidth}
            top={top}
            floor={floor}
            whole={whole}
            method={method}
          />
        )}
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
