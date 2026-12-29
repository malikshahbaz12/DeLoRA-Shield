/**
 * MergeFigure: how one round made its model. On the left the model every node started from; one
 * strand per node, in the order of their ids; the upright line is the firewall. A strand that was
 * left out ends there with its verdict's mark. The others run on into the new model on the right.
 * All strands have the same width: the merge gives every update the same say before trimming.
 *
 * Up and Down move between the nodes, Enter opens one.
 */
import { Fragment, useRef, useState, type KeyboardEvent } from "react";

import { formatCount, formatDurationS, formatHash, formatRate } from "../../lib/format";
import { reasonLabel, reasonCode } from "../../lib/reasons";
import { VERDICTS } from "../../lib/verdicts";
import { fittingLabels, shortNames } from "../charts/plot";
import { Readout, ReadoutRow } from "../charts/PlotParts";
import { useWidth } from "../charts/useWidth";
import { Mark2D } from "../spectral/Shapes2D";
import { mergedText, stepOf, type Lineage, type LineageNode } from "./lineageText";

const TOP = 34;
const FOOT = 14;
const LEFT = 148;
const RIGHT = 164;
const FAN = 84;
/** From the firewall's line to the new model: at least this, and a third of a wide figure. */
const GATHER = 128;
/** Width of a character of a node's name, and the room between a name and its strand. */
const CHAR_PX = 7.25;
const NAME_GAP = 10;
/** The least that is seen of a strand between its name and the firewall. */
const STRAND = 32;
const NARROWEST = 640;
const LINE_HEIGHT = 14;

/** Room per node: a small round breathes, sixty nodes still fit on one screen. */
function rowPx(n: number): number {
  if (n <= 12) return 26;
  if (n <= 24) return 20;
  return n <= 40 ? 14 : 10;
}

/** An S-shaped strand between two points, level at both ends. */
function strand(x0: number, y0: number, x1: number, y1: number): string {
  const half = (x0 + x1) / 2;
  return `M${String(x0)} ${String(y0)}C${String(half)} ${String(y0)} ${String(half)} ${String(y1)} ${String(x1)} ${String(y1)}`;
}

function described(n: LineageNode): string {
  const verdict = n.verdict === null ? "not judged" : VERDICTS[n.verdict].label.toLowerCase();
  const went =
    n.merged === null ? "nothing was merged" : n.merged ? "in the new model" : "left out";
  return `${n.client_id}: ${verdict}, ${went}`;
}

export function MergeFigure({
  lineage: l,
  onSelect,
}: {
  lineage: Lineage;
  onSelect: (node: string) => void;
}) {
  const [box, measured] = useWidth<HTMLDivElement>(960);
  const marks = useRef<(SVGGElement | null)[]>([]);
  const [active, setActive] = useState(0);
  const [shown, setShown] = useState<number | null>(null);
  const step = stepOf(l);
  const { nodes } = l;
  const judged = nodes.some((n) => n.verdict !== null);
  const waiting = l.under_way;
  /** The strands end before the firewall: it has not judged this round, or never came to it. */
  const open = waiting || l.abandoned;
  /** Nodes of such a round that have not trained: they have a place but no name. */
  const missing = open ? Math.max(0, (l.expected ?? 0) - nodes.length) : 0;
  const places = nodes.length + missing;

  const row = rowPx(places);
  const height = TOP + Math.max(4, places) * row + FOOT;
  const middle = TOP + (height - TOP - FOOT) / 2;
  const at = (i: number) => middle + (i - (places - 1) / 2) * row;
  const ys = nodes.map((_, i) => at(i));
  const xNode = LEFT + FAN;

  const { names } = shortNames(nodes.map((n) => n.client_id));
  const out = nodes.map((n) => n.merged === false || (n.verdict !== null && n.verdict !== "ALLOW"));
  const named = fittingLabels(
    ys,
    ys.map(() => LINE_HEIGHT),
    out,
    0,
  );
  // Every strand goes on behind the longest name, so the names stand free in one column.
  const longest = Math.max(0, ...names.filter((_, i) => named[i] === true).map((n) => n.length));
  const xStrand = longest === 0 ? xNode : xNode + 8 + longest * CHAR_PX + NAME_GAP;
  // The firewall never stands in the names: a small screen scrolls instead.
  const narrowest = Math.max(NARROWEST, Math.ceil(xStrand) + STRAND + GATHER + RIGHT);
  const width = Math.max(narrowest, measured);
  const xEnd = width - RIGHT;
  const xLine = Math.max(
    Math.ceil(xStrand) + STRAND,
    xEnd - Math.max(GATHER, Math.round(width * 0.3)),
  );
  const readout = shown === null ? undefined : nodes[shown];

  const move = (to: number) => {
    const i = Math.max(0, Math.min(nodes.length - 1, to));
    setActive(i);
    marks.current[i]?.focus();
  };
  const onKeyDown = (e: KeyboardEvent, i: number) => {
    if (e.key === "ArrowDown") move(i + 1);
    else if (e.key === "ArrowUp") move(i - 1);
    else if (e.key === "Home") move(0);
    else if (e.key === "End") move(nodes.length - 1);
    else if (e.key === "Enter" || e.key === " ") onSelect(nodes[i]?.client_id ?? "");
    else return;
    e.preventDefault();
  };

  const made = step !== undefined && step.merge !== "none";
  return (
    <div className="overflow-x-auto">
      <div
        ref={box}
        className="relative"
        style={{ minWidth: narrowest }}
        data-testid="merge-figure"
      >
        <svg
          width={width}
          height={height}
          role="group"
          aria-label={`${String(nodes.length)} nodes between the model they started from and the new one. Up and Down move between them.`}
          className="block"
        >
          {/* what every node started from */}
          <g>
            <text x={0} y={middle - 12} className="fill-ink text-base font-semibold">
              {l.model?.name ?? "Generated"}
            </text>
            <text x={0} y={middle + 5} className="fill-ink-muted text-xs">
              {l.model === null ? "no model trained" : "open-source model"}
            </text>
            <text x={0} y={middle + 21} className="fill-ink-muted font-mono text-xs">
              {step?.started_from == null
                ? "start not recorded"
                : `+ ${formatHash(step.started_from.content_sha256).slice(0, 9)}`}
            </text>
            <circle cx={LEFT} cy={middle} r={4} className="fill-ink" />
          </g>
          {/* the firewall */}
          {(judged || open) && (
            <g>
              <line
                x1={xLine}
                x2={xLine}
                y1={TOP - 14}
                y2={height}
                strokeWidth={2}
                strokeDasharray={open ? "4 3" : undefined}
                className="stroke-ink"
              />
              <text x={xLine} y={12} textAnchor="middle" className="fill-ink text-xs font-medium">
                {waiting ? "Firewall, waiting" : l.abandoned ? "Firewall, not reached" : "Firewall"}
              </text>
            </g>
          )}
          {Array.from({ length: missing }, (_, k) => {
            const y = at(nodes.length + k);
            return (
              <g key={`missing-${String(k)}`} data-testid="missing-node">
                <path
                  d={strand(LEFT, middle, xNode, y)}
                  fill="none"
                  strokeDasharray="2.4 3"
                  className="stroke-border-strong"
                />
                <circle cx={xNode} cy={y} r={2.5} className="fill-surface stroke-ink-subtle" />
              </g>
            );
          })}
          <text x={xNode} y={12} className="fill-ink-muted text-xs">
            Nodes
          </text>
          {nodes.map((n, i) => {
            const y = ys[i] ?? middle;
            const color =
              n.verdict === null
                ? ""
                : n.verdict === "ALLOW"
                  ? "var(--ds-ink-subtle)"
                  : `var(${VERDICTS[n.verdict].cssVar})`;
            const pointed = shown === i;
            const left = out[i] === true;
            const labelled = named[i] === true || pointed;
            const strandClass = pointed
              ? "stroke-accent"
              : left
                ? "stroke-ink-subtle"
                : "stroke-ink-muted";
            const wide = pointed ? 2.5 : 1.25;
            return (
              <Fragment key={n.client_id}>
                <g
                  ref={(el) => {
                    marks.current[i] = el;
                  }}
                  role="button"
                  tabIndex={i === active ? 0 : -1}
                  aria-label={described(n)}
                  data-merged={n.merged ?? undefined}
                  className="cursor-pointer"
                  onClick={() => {
                    setActive(i);
                    onSelect(n.client_id);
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
                  <rect
                    x={xNode - 8}
                    y={y - row / 2}
                    width={xLine - xNode + 100}
                    height={row}
                    className="fill-transparent"
                  />
                  <g fill="none" strokeWidth={wide} className={strandClass}>
                    <path d={strand(LEFT, middle, xNode, y)} />
                    <path
                      d={`M${String(xStrand)} ${String(y)}H${String(open ? xLine - 28 : xLine)}`}
                    />
                    {n.merged === true && (
                      <path
                        d={strand(xLine, y, xEnd, middle)}
                        strokeWidth={pointed ? 2.5 : 1.75}
                        className={pointed ? undefined : "stroke-ink"}
                      />
                    )}
                  </g>
                  <circle cx={xNode} cy={y} r={2.5} className="fill-ink" />
                  {labelled && (
                    <text
                      x={xNode + 8}
                      y={y}
                      dy="0.32em"
                      paintOrder="stroke"
                      strokeWidth={4}
                      className={
                        left || pointed
                          ? "fill-ink stroke-surface font-mono text-xs font-medium"
                          : "fill-ink-muted stroke-surface font-mono text-xs"
                      }
                    >
                      {names[i]}
                    </text>
                  )}
                  {n.verdict !== null && left && (
                    <Mark2D
                      verdict={n.verdict}
                      x={xLine}
                      y={y}
                      r={5}
                      fill={color}
                      stroke="var(--ds-surface)"
                    />
                  )}
                </g>
                {/* Beside the button, not in it: the button's own name already says the verdict. */}
                {left && labelled && n.verdict !== null && (
                  <text
                    aria-hidden
                    pointerEvents="none"
                    x={xLine + 12}
                    y={y}
                    dy="0.32em"
                    paintOrder="stroke"
                    strokeWidth={4}
                    className="fill-ink stroke-surface text-xs"
                  >
                    {VERDICTS[n.verdict].label}
                  </text>
                )}
              </Fragment>
            );
          })}
          {/* the model the round made */}
          <g>
            <circle
              cx={xEnd}
              cy={middle}
              r={made ? 5 : 4}
              strokeWidth={1.5}
              strokeDasharray={made ? undefined : "2.4 2"}
              className={made ? "fill-ink stroke-ink" : "fill-surface stroke-ink-subtle"}
            />
            <text x={xEnd + 14} y={middle - 12} className="fill-ink text-base font-semibold">
              {made || waiting ? "New model" : "No new model"}
            </text>
            <text x={xEnd + 14} y={middle + 5} className="fill-ink-muted text-xs">
              {waiting || step === undefined ? "not made yet" : mergedText(step)}
            </text>
            {made && (
              <text x={xEnd + 14} y={middle + 21} className="fill-ink-muted font-mono text-xs">
                {step.made === null
                  ? "file not saved"
                  : formatHash(step.made.content_sha256).slice(0, 9)}
              </text>
            )}
            {step?.cta != null && (
              <text x={xEnd + 14} y={middle + 37} className="fill-ink-muted text-xs">
                accuracy {formatRate(step.cta)}
              </text>
            )}
            {step?.asr != null && (
              <text x={xEnd + 14} y={middle + 53} className="fill-ink-muted text-xs">
                attack success {formatRate(step.asr)}
              </text>
            )}
          </g>
        </svg>
        {readout !== undefined && shown !== null && (
          <Readout x={xNode + 40} y={Math.min(ys[shown] ?? 0, height - 110)} width={width * 2}>
            <span className="block font-mono text-sm font-medium">{readout.client_id}</span>
            <ReadoutRow
              name="Verdict"
              value={readout.verdict === null ? "not judged" : VERDICTS[readout.verdict].label}
            />
            {readout.reasons[0] !== undefined && (
              <ReadoutRow name="Reason" value={reasonLabel(reasonCode(readout.reasons[0]))} />
            )}
            {readout.n_samples !== null && (
              <ReadoutRow name="Trained on" value={`${formatCount(readout.n_samples)} samples`} />
            )}
            {readout.train_seconds !== null && (
              <ReadoutRow name="Training took" value={formatDurationS(readout.train_seconds)} />
            )}
            <ReadoutRow name="Update" value={formatHash(readout.update_sha256)} />
          </Readout>
        )}
      </div>
    </div>
  );
}
