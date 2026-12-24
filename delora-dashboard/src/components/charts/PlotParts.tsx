/**
 * The parts every chart shares, so all charts read alike: a scale with ticks at the left, light
 * gridlines, one dashed threshold line with its set-point mark on the scale, and a white readout
 * beside the mark under the pointer. All text is 12 px in the text colours.
 *
 * When a round's values change or the next round takes its place, marks glide to their new
 * position (GLIDE, 200 ms; at once with reduced motion), so the eye sees what moved.
 */
import type { CSSProperties, ReactNode } from "react";

import { cn } from "../../lib/cn";
import type { Axis } from "./plot";

/** For a mark placed with `placed`. */
export const GLIDE = "transition-transform duration-200 ease-out";

/** Position as a CSS transform, which can glide; SVG attributes jump. */
export function placed(x: number, y: number, scaleY?: number): CSSProperties {
  const move = `translate(${String(x)}px, ${String(y)}px)`;
  return { transform: scaleY === undefined ? move : `${move} scaleY(${String(scaleY)})` };
}

/** Gridlines and tick labels for a vertical scale. `y` maps a value to a pixel. */
export function YScale({
  axis,
  y,
  left,
  right,
  format,
}: {
  axis: Axis;
  y: (v: number) => number;
  left: number;
  right: number;
  format: (v: number, decimals: number) => string;
}) {
  return (
    <g aria-hidden>
      {axis.ticks.map((t) => {
        const py = Math.round(y(t)) + 0.5;
        return (
          <g key={t}>
            <line x1={left} x2={right} y1={py} y2={py} className="stroke-border" />
            <line x1={left - 4} x2={left} y1={py} y2={py} className="stroke-ink-subtle" />
            <text
              x={left - 12}
              y={py}
              dy="0.32em"
              textAnchor="end"
              className="tabular fill-ink-muted text-xs"
            >
              {format(t, axis.decimals)}
            </text>
          </g>
        );
      })}
    </g>
  );
}

/** The scale's own line, from the top of the plot to its floor. */
export function ScaleLine({ x, top, bottom }: { x: number; top: number; bottom: number }) {
  return (
    <line
      aria-hidden
      x1={x - 0.5}
      x2={x - 0.5}
      y1={top}
      y2={bottom}
      className="stroke-ink-subtle"
    />
  );
}

/**
 * The threshold: a dashed line across the plot, a set-point mark on the scale, and its value in
 * the margin at the right, where no data can cover it. A long label (`inside`) stands on the line
 * instead, on a white outline.
 */
export function ThresholdLine({
  y,
  left,
  right,
  label,
  note,
  inside = false,
  firewall = false,
}: {
  y: number;
  left: number;
  right: number;
  label: string;
  note?: string | undefined;
  inside?: boolean;
  /** The firewall's own threshold: solid and heavy, as FirewallLine. Any other target is dashed. */
  firewall?: boolean;
}) {
  const py = Math.round(y) + (firewall ? 0 : 0.5);
  return (
    <g data-testid="threshold-line" className={GLIDE} style={placed(0, py)}>
      <line
        x1={left}
        x2={right}
        y1={0}
        y2={0}
        className="stroke-ink"
        {...(firewall ? { strokeWidth: 2 } : { strokeDasharray: "6 4" })}
      />
      <path d={`M${String(left)} 0l-8 -4v8z`} className="fill-ink" />
      <text
        x={inside ? right : right + 8}
        y={inside ? -8 : 0}
        dy={inside ? undefined : "0.32em"}
        textAnchor={inside ? "end" : "start"}
        paintOrder="stroke"
        strokeWidth={inside ? 4 : 0}
        className="tabular fill-ink stroke-surface text-xs font-medium"
      >
        {label}
      </text>
      {note !== undefined && (
        <text x={right + 8} y={16} dy="0.32em" className="fill-ink-muted text-xs">
          {note}
        </text>
      )}
    </g>
  );
}

/** The firewall's line: solid and heavy, over everything it judges. */
export function FirewallLine({
  y,
  from,
  to,
  labelX,
  value,
  note,
  large = false,
}: {
  y: number;
  from: number;
  to: number;
  labelX: number;
  value: string;
  note?: string | undefined;
  large?: boolean;
}) {
  const py = Math.round(y);
  return (
    <g data-testid="threshold-line" className={GLIDE} style={placed(0, py)}>
      <line x1={from} x2={to} y1={0} y2={0} strokeWidth={2} className="stroke-ink" />
      <text
        x={labelX}
        y={-10}
        className={cn("tabular fill-ink font-medium", large ? "text-lg" : "text-sm")}
      >
        {value}
      </text>
      <text x={labelX} y={20} className="fill-ink-muted text-xs">
        threshold
        {note !== undefined && `, ${note}`}
      </text>
    </g>
  );
}

/** The values of the mark under the pointer or the keyboard focus. */
export function Readout({
  x,
  y,
  width,
  children,
  className,
}: {
  x: number;
  y: number;
  width: number;
  children: ReactNode;
  className?: string;
}) {
  const flip = x > width / 2;
  return (
    <div
      role="tooltip"
      className={cn(
        "pointer-events-none absolute z-10 rounded-sm border border-border-strong bg-surface px-2.5 py-1.5 text-sm shadow-overlay",
        className,
      )}
      style={{ top: y, ...(flip ? { right: width - x + 12 } : { left: x + 12 }) }}
    >
      {children}
    </div>
  );
}

/** One line of a readout: a name and its value. */
export function ReadoutRow({ name, value }: { name: ReactNode; value: ReactNode }) {
  return (
    <span className="flex items-baseline justify-between gap-4 whitespace-nowrap">
      <span className="text-xs text-ink-muted">{name}</span>
      <span className="font-mono text-sm tabular">{value}</span>
    </span>
  );
}
