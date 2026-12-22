/**
 * GateScale: one gate on a ruler. The band is the part of the scale that meets the target, the tick
 * is the target, the dot is what was measured; a gate nobody measured has no dot. The scale starts
 * at zero and is the gate's own, since targets differ by a factor of a hundred. The exact numbers
 * and the status word stand in the columns beside it, so the drawing is hidden from screen readers.
 */
import type { Gate } from "./gates";

/** The end of a gate's scale: 100% for large rates, otherwise a little past the larger value. */
export function gateScaleMax(gate: Pick<Gate, "target" | "measured" | "unit">): number {
  const most = Math.max(gate.target, gate.measured ?? 0);
  if (gate.unit === "ratio") return most >= 0.5 ? 1 : most === 0 ? 0.01 : Math.min(1, most * 2);
  return most === 0 ? 1 : most * 1.25;
}

export function GateScale({ gate }: { gate: Gate }) {
  const max = gateScaleMax(gate);
  const at = (v: number) => `${String(Math.min(100, Math.max(0, (v / max) * 100)))}%`;
  const upTo = gate.comparison === "lt" || gate.comparison === "le";
  return (
    <span aria-hidden data-testid="gate-scale" className="relative block h-4 w-40">
      <span className="absolute inset-x-0 top-1/2 border-t border-border-strong" />
      <span
        className="absolute top-1/2 h-1.5 -translate-y-1/2 bg-border-strong"
        style={upTo ? { left: 0, width: at(gate.target) } : { left: at(gate.target), right: 0 }}
      />
      <span
        className="absolute inset-y-0 -ml-px border-l-2 border-ink"
        style={{ left: at(gate.target) }}
      />
      {gate.measured !== null && (
        <span
          className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-ink transition-[left] duration-200"
          style={{ left: at(gate.measured) }}
        />
      )}
    </span>
  );
}
