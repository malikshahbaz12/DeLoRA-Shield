/**
 * ClusterScatter2D: SVG PC1 x PC2 scatter with the same encodings as the 3D view (shape and
 * colour from the engine verdict, thin ring for ground-truth attackers when the overlay is on).
 * Used when WebGL is unavailable or the user picks 2D. Points are keyboard reachable.
 *
 * The frame carries the projection's own coordinates, with one scale for both axes, so the
 * distance between two clients can be read off. The selected client, and the one the reader points
 * at in another chart, are named beside their mark, and clients that stand on one spot are counted;
 * only selection and ground truth draw a ring.
 */
import { useState } from "react";

import { cn } from "../../lib/cn";
import { formatNumber } from "../../lib/format";
import { VERDICTS } from "../../lib/verdicts";
import { GLIDE, placed, Readout } from "../charts/PlotParts";
import { linear } from "../charts/plot";
import { useWidth } from "../charts/useWidth";
import { VerdictBadge } from "../shared/VerdictBadge";
import { equalAxes, piles, placeName, PLOT_PX, plotLabels } from "./plotFrame";
import { axisLabels, type Projection, type ProjectionPoint } from "./projection";
import { Mark2D } from "./Shapes2D";

const H = PLOT_PX;
const LEFT = 64;
const PAD = 12;
const FOOT = 44;
/** Room for the outermost client's mark and ring inside the frame. */
const ROOM = 18;
/** Width of one 12 px mono character. */
const CHAR_PX = 7.3;
/** Marks closer than this cover each other. */
const PILE_PX = 4;

export interface ClusterScatter2DProps {
  projection: Projection;
  selectedId: string | null;
  onSelect: (id: string) => void;
  attackers: Set<string> | null;
  topScores: (id: string) => string;
  /**
   * Studio role overlay (I-31): designated role by client id, drawn as a ring around the point,
   * solid ink = honest, dashed ink = malicious (never a verdict colour). Replaces `attackers`.
   */
  roles?: ReadonlyMap<string, "honest" | "malicious"> | undefined;
  /** The client the reader points at in another chart. */
  pointedId?: string | null;
  onPoint?: ((id: string | null) => void) | undefined;
}

export function ClusterScatter2D({
  projection,
  selectedId,
  onSelect,
  attackers,
  topScores,
  roles,
  pointedId = null,
  onPoint,
}: ClusterScatter2DProps) {
  const [box, W] = useWidth<HTMLDivElement>(640);
  const [hover, setHover] = useState<ProjectionPoint | null>(null);
  const [lx, ly] = axisLabels(projection);
  const frame = { left: LEFT, right: Math.max(LEFT + 1, W - PAD), top: PAD, bottom: H - FOOT };
  const raw = (p: ProjectionPoint, i: number) => p.raw[i] ?? 0;
  const axes = equalAxes(
    projection.points.map((p) => raw(p, 0)),
    projection.points.map((p) => raw(p, 1)),
    frame.right - frame.left,
    frame.bottom - frame.top,
    ROOM,
  );
  const sx = linear(axes.x, frame.left, frame.right);
  const sy = linear(axes.y, frame.bottom, frame.top);
  const place = (p: ProjectionPoint) => [sx(raw(p, 0)), sy(raw(p, 1))] as const;
  const marks = projection.points.map(place);
  // Its own pointer has the readout, which names the client already.
  const outside =
    hover === null ? projection.points.find((p) => p.client_id === pointedId) : undefined;
  const labels = plotLabels(
    projection.points.map((p) => p.client_id),
    piles(marks, PILE_PX),
    new Set([selectedId, outside?.client_id].filter((id) => id != null)),
  );
  const point = (p: ProjectionPoint | null) => {
    setHover(p);
    onPoint?.(p?.client_id ?? null);
  };
  return (
    <div ref={box} className="relative">
      <svg
        width={W}
        height={H}
        className="block"
        role="group"
        aria-label={`Client scatter, ${lx} by ${ly}`}
        data-testid="scatter-2d"
      >
        {axes.x.ticks.map((t) => (
          <g key={t} data-axis="x" data-value={t} data-at={sx(t)}>
            <line
              x1={Math.round(sx(t)) + 0.5}
              x2={Math.round(sx(t)) + 0.5}
              y1={frame.top}
              y2={frame.bottom + 4}
              className={t === 0 ? "stroke-border-strong" : "stroke-border"}
            />
            <text
              x={sx(t)}
              y={frame.bottom + 17}
              textAnchor="middle"
              className="tabular fill-ink-muted text-xs"
            >
              {formatNumber(t, axes.x.decimals)}
            </text>
          </g>
        ))}
        {axes.y.ticks.map((t) => (
          <g key={t} data-axis="y" data-value={t} data-at={sy(t)}>
            <line
              x1={frame.left - 4}
              x2={frame.right}
              y1={Math.round(sy(t)) + 0.5}
              y2={Math.round(sy(t)) + 0.5}
              className={t === 0 ? "stroke-border-strong" : "stroke-border"}
            />
            <text
              x={frame.left - 10}
              y={sy(t)}
              dy="0.32em"
              textAnchor="end"
              className="tabular fill-ink-muted text-xs"
            >
              {formatNumber(t, axes.y.decimals)}
            </text>
          </g>
        ))}
        <rect
          x={frame.left + 0.5}
          y={frame.top + 0.5}
          width={frame.right - frame.left - 1}
          height={frame.bottom - frame.top - 1}
          className="fill-none stroke-ink-subtle"
        />
        <text
          x={(frame.left + frame.right) / 2}
          y={H - 6}
          textAnchor="middle"
          className="fill-ink text-xs font-medium"
        >
          {lx}
        </text>
        <text
          textAnchor="middle"
          className="fill-ink text-xs font-medium"
          transform={`translate(14 ${String((frame.top + frame.bottom) / 2)}) rotate(-90)`}
        >
          {ly}
        </text>
        {projection.points.map((p) => {
          const selected = p.client_id === selectedId;
          const truth = attackers?.has(p.client_id) === true;
          const role = roles?.get(p.client_id);
          const pointed = p === outside;
          return (
            <g
              key={p.client_id}
              role="button"
              tabIndex={0}
              aria-label={`${p.client_id}, ${VERDICTS[p.verdict].label}${truth ? ", simulation ground truth: attacker" : ""}${role ? `, designated role (you assigned): ${role}` : ""}`}
              aria-pressed={selected}
              data-verdict={p.verdict}
              className={`cursor-pointer ${GLIDE}`}
              style={placed(...place(p))}
              onClick={() => {
                onSelect(p.client_id);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(p.client_id);
                }
              }}
              onMouseEnter={() => {
                point(p);
              }}
              onMouseLeave={() => {
                point(null);
              }}
              onFocus={() => {
                point(p);
              }}
              onBlur={() => {
                point(null);
              }}
            >
              {/* A target of 24 px around a mark of 12. */}
              <circle r={12} className="fill-transparent" />
              {truth && (
                <circle
                  r={11}
                  fill="none"
                  className="stroke-ink"
                  strokeWidth={1}
                  data-testid="truth-ring"
                />
              )}
              {role && (
                <circle
                  r={11}
                  fill="none"
                  className="stroke-ink"
                  strokeWidth={1.5}
                  strokeDasharray={role === "malicious" ? "3 2.5" : undefined}
                  data-testid="role-ring"
                  data-role={role}
                />
              )}
              {selected && <circle r={14} fill="none" className="stroke-accent" strokeWidth={2} />}
              <Mark2D
                verdict={p.verdict}
                x={0}
                y={0}
                r={pointed ? 8 : 6}
                fill={
                  p.verdict === "ALLOW"
                    ? "var(--ds-ink-subtle)"
                    : `var(${VERDICTS[p.verdict].cssVar})`
                }
                stroke="var(--ds-surface)"
              />
            </g>
          );
        })}
        {/* Over all marks, so that no later client covers a name. */}
        {labels.map((label) => {
          const p = projection.points.find((q) => q.client_id === label.id);
          if (p === undefined) return null;
          const at = placeName(place(p), label.text.length * CHAR_PX, marks, frame);
          return (
            <text
              key={label.id}
              x={at.x}
              y={at.y}
              dy="0.32em"
              textAnchor={at.anchor}
              paintOrder="stroke"
              strokeWidth={4}
              className={cn(
                "pointer-events-none fill-ink stroke-surface text-xs font-medium",
                label.kind === "name" && "font-mono",
              )}
              data-testid={label.kind === "name" ? "client-name" : "pile"}
            >
              {label.text}
            </text>
          );
        })}
      </svg>
      {hover && (
        <Readout x={place(hover)[0]} y={Math.max(0, place(hover)[1] - 24)} width={W}>
          <span className="flex items-center justify-between gap-4">
            <span className="font-mono font-medium">{hover.client_id}</span>
            <VerdictBadge verdict={hover.verdict} size="sm" />
          </span>
          {topScores(hover.client_id) !== "" && (
            <span className="mt-1 block text-xs text-ink-muted">{topScores(hover.client_id)}</span>
          )}
        </Readout>
      )}
    </div>
  );
}
