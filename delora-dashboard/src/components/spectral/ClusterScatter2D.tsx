/**
 * ClusterScatter2D: SVG PC1 x PC2 scatter with the same encodings as the 3D view (shape and
 * colour from the engine verdict, thin ring for ground-truth attackers when the overlay is on).
 * Used when WebGL is unavailable or the user picks 2D. Points are keyboard reachable.
 */
import { useState } from "react";

import { cn } from "../../lib/cn";
import { VERDICTS } from "../../lib/verdicts";
import { useChartColors } from "../charts/useChartColors";
import { axisLabels, coord, type Projection, type ProjectionPoint } from "./projection";
import { Mark2D } from "./Shapes2D";

const W = 640;
const H = 420;
const PAD = 40;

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
  const colors = useChartColors();
  const [hover, setHover] = useState<ProjectionPoint | null>(null);
  const [lx, ly] = axisLabels(projection);
  const sx = (v: number) => PAD + ((v + 1) / 2) * (W - 2 * PAD);
  const sy = (v: number) => H - PAD - ((v + 1) / 2) * (H - 2 * PAD);
  const colorOf: Record<string, string> = {
    ALLOW: colors.allow,
    QUARANTINE: colors.quarantine,
    BLOCK: colors.block,
    REJECT: colors.reject,
  };
  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${String(W)} ${String(H)}`}
        className="h-auto w-full"
        role="group"
        aria-label={`Client scatter, ${lx} by ${ly}`}
        data-testid="scatter-2d"
      >
        {[-1, -0.5, 0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1={sx(t)} x2={sx(t)} y1={PAD} y2={H - PAD} stroke={colors.border} />
            <line x1={PAD} x2={W - PAD} y1={sy(t)} y2={sy(t)} stroke={colors.border} />
          </g>
        ))}
        <text x={W / 2} y={H - 8} textAnchor="middle" fontSize="12" fill={colors.muted}>
          {lx}
        </text>
        <text
          x={12}
          y={H / 2}
          textAnchor="middle"
          fontSize="12"
          fill={colors.muted}
          transform={`rotate(-90 12 ${String(H / 2)})`}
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
              className="cursor-pointer focus:outline-none"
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
                  stroke={colors.text}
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
                  stroke={colors.text}
                  strokeWidth={1.5}
                  strokeDasharray={role === "malicious" ? "3 2.5" : undefined}
                  data-testid="role-ring"
                  data-role={role}
                />
              )}
              {selected && (
                <circle cx={x} cy={y} r={14} fill="none" stroke={colors.accent} strokeWidth={2} />
              )}
              <Mark2D
                verdict={p.verdict}
                x={x}
                y={y}
                r={6}
                fill={colorOf[p.verdict] ?? colors.muted}
                stroke={colors.surface}
              />
            </g>
          );
        })}
      </svg>
      {hover && (
        <div
          role="tooltip"
          className={cn(
            "pointer-events-none absolute z-10 rounded-sm border border-border bg-surface px-2 py-1 text-sm shadow-overlay",
          )}
          style={{
            left: `${String((sx(coord(hover, 0)) / W) * 100)}%`,
            top: `${String((sy(coord(hover, 1)) / H) * 100)}%`,
            transform: "translate(12px, -50%)",
          }}
        >
          <span className="block font-mono">{hover.client_id}</span>
          <span className="block">{VERDICTS[hover.verdict].label}</span>
          <span className="block font-mono text-xs text-ink-muted">
            {topScores(hover.client_id)}
          </span>
        </div>
      )}
    </div>
  );
}
