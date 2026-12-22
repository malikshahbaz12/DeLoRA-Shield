/**
 * ClusterScatter2D: SVG PC1 x PC2 scatter with the same encodings as the 3D view (shape and
 * colour from the engine verdict, thin ring for ground-truth attackers when the overlay is on).
 * Used when WebGL is unavailable or the user picks 2D. Points are keyboard reachable.
 */
import { useState } from "react";

import { VERDICTS } from "../../lib/verdicts";
import { Readout } from "../charts/PlotParts";
import { useWidth } from "../charts/useWidth";
import { VerdictBadge } from "../shared/VerdictBadge";
import { axisLabels, coord, type Projection, type ProjectionPoint } from "./projection";
import { Mark2D } from "./Shapes2D";

const H = 500;
const LEFT = 28;
const PAD = 16;
const FOOT = 32;
/** The outermost client always stands at 1 or -1: room for its mark and ring inside the frame. */
const ROOM = 14;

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
}

export function ClusterScatter2D({
  projection,
  selectedId,
  onSelect,
  attackers,
  topScores,
  roles,
}: ClusterScatter2DProps) {
  const [box, W] = useWidth<HTMLDivElement>(640);
  const [hover, setHover] = useState<ProjectionPoint | null>(null);
  const [lx, ly] = axisLabels(projection);
  const frame = { left: LEFT, right: W - PAD, top: PAD, bottom: H - FOOT };
  const sx = (v: number) =>
    frame.left + ROOM + ((v + 1) / 2) * (frame.right - frame.left - 2 * ROOM);
  const sy = (v: number) =>
    frame.bottom - ROOM - ((v + 1) / 2) * (frame.bottom - frame.top - 2 * ROOM);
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
        <rect
          x={frame.left + 0.5}
          y={frame.top + 0.5}
          width={Math.max(0, frame.right - frame.left)}
          height={frame.bottom - frame.top}
          className="fill-none stroke-border"
        />
        {[-0.5, 0, 0.5].map((t) => (
          <g key={t} className={t === 0 ? "stroke-border-strong" : "stroke-border"}>
            <line
              x1={Math.round(sx(t)) + 0.5}
              x2={Math.round(sx(t)) + 0.5}
              y1={frame.top}
              y2={frame.bottom}
            />
            <line
              x1={frame.left}
              x2={frame.right}
              y1={Math.round(sy(t)) + 0.5}
              y2={Math.round(sy(t)) + 0.5}
            />
          </g>
        ))}
        <text x={sx(0)} y={H - 8} textAnchor="middle" className="fill-ink-muted text-xs">
          {lx}
        </text>
        <text
          textAnchor="middle"
          className="fill-ink-muted text-xs"
          transform={`translate(12 ${String(sy(0))}) rotate(-90)`}
        >
          {ly}
        </text>
        {projection.points.map((p) => {
          const x = sx(coord(p, 0));
          const y = sy(coord(p, 1));
          const selected = p.client_id === selectedId;
          const truth = attackers?.has(p.client_id) === true;
          const role = roles?.get(p.client_id);
          return (
            <g
              key={p.client_id}
              role="button"
              tabIndex={0}
              aria-label={`${p.client_id}, ${VERDICTS[p.verdict].label}${truth ? ", simulation ground truth: attacker" : ""}${role ? `, designated role (you assigned): ${role}` : ""}`}
              aria-pressed={selected}
              data-verdict={p.verdict}
              className="cursor-pointer"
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
                setHover(p);
              }}
              onMouseLeave={() => {
                setHover(null);
              }}
              onFocus={() => {
                setHover(p);
              }}
              onBlur={() => {
                setHover(null);
              }}
            >
              {truth && (
                <circle
                  cx={x}
                  cy={y}
                  r={11}
                  fill="none"
                  className="stroke-ink"
                  strokeWidth={1}
                  data-testid="truth-ring"
                />
              )}
              {role && (
                <circle
                  cx={x}
                  cy={y}
                  r={11}
                  fill="none"
                  className="stroke-ink"
                  strokeWidth={1.5}
                  strokeDasharray={role === "malicious" ? "3 2.5" : undefined}
                  data-testid="role-ring"
                  data-role={role}
                />
              )}
              {selected && (
                <circle
                  cx={x}
                  cy={y}
                  r={14}
                  fill="none"
                  className="stroke-accent"
                  strokeWidth={2}
                />
              )}
              <Mark2D
                verdict={p.verdict}
                x={x}
                y={y}
                r={6}
                fill={`var(${VERDICTS[p.verdict].cssVar})`}
                stroke="var(--ds-surface)"
              />
            </g>
          );
        })}
      </svg>
      {hover && (
        <Readout x={sx(coord(hover, 0))} y={Math.max(0, sy(coord(hover, 1)) - 24)} width={W}>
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
