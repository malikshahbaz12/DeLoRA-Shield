/**
 * GateScale: one gate on a ruler. The band is the part of the scale that meets the target, the tick
 * is the target, the dot is what was measured and the thin line is its 95% interval, when the rate
 * was counted; a gate nobody measured has no dot. The scale starts at zero and is the gate's own,
 * since targets differ by a factor of a hundred. The exact numbers and the status word stand beside
 * it, so the drawing is hidden from screen readers. GateMarks is the key to it.
 */
import { IntervalLine } from "../charts/Interval";
import { CONFIDENCE, type Gate } from "./gates";

/** The end of a gate's scale: 100% for large rates, otherwise a little past the larger value and
 *  past the end of the interval. */
export function gateScaleMax(
  gate: Pick<Gate, "target" | "measured" | "unit"> & Partial<Pick<Gate, "count">>,
): number {
  const most = Math.max(gate.target, gate.measured ?? 0);
  if (gate.unit !== "ratio") return most === 0 ? 1 : most * 1.25;
  if (most >= 0.5) return 1;
  const own = most === 0 ? 0.01 : most * 2;
  return Math.min(1, Math.max(own, (gate.count?.high ?? 0) * 1.1));
}

export function GateScale({ gate }: { gate: Gate }) {
  const max = gateScaleMax(gate);
  const at = (v: number) => `${String(Math.min(100, Math.max(0, (v / max) * 100)))}%`;
  const upTo = gate.comparison === "lt" || gate.comparison === "le";
  return (
    <span
      aria-hidden
      data-testid="gate-scale"
      className="relative block h-5 w-40 min-[1440px]:w-52"
    >
      <span className="absolute inset-x-0 top-1/2 border-t border-border-strong" />
      <span
        className="absolute top-1/2 h-1.5 -translate-y-1/2 bg-border-strong"
        style={upTo ? { left: 0, width: at(gate.target) } : { left: at(gate.target), right: 0 }}
      />
      <span
        className="absolute inset-y-0.5 -ml-px border-l-2 border-ink"
        style={{ left: at(gate.target) }}
      />
      {gate.measured !== null && (
        <span
          className="absolute top-1/2 z-[1] size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-ink transition-[left] duration-200"
          style={{ left: at(gate.measured) }}
        />
      )}
      {gate.count !== null && (
        <IntervalLine low={gate.count.low} high={gate.count.high} max={max} />
      )}
    </span>
  );
}

/** What the marks of the scales mean, and how to read a line that crosses its target. */
export function GateMarks() {
  const mark = "flex items-center gap-2";
  return (
    <div className="space-y-2 border-t border-border px-4 py-3 text-xs">
      <ul aria-label="Marks" className="flex flex-wrap gap-x-5 gap-y-1">
        <li className={mark}>
          <span aria-hidden className="h-1.5 w-5 bg-border-strong" />
          Meets the target
        </li>
        <li className={mark}>
          <span aria-hidden className="h-3.5 border-l-2 border-ink" />
          Target
        </li>
        <li className={mark}>
          <span aria-hidden className="size-2 rounded-full bg-ink" />
          Measured
        </li>
        <li className={mark}>
          <span aria-hidden className="relative h-2 w-5 border-x border-ink">
            <span className="absolute inset-x-0 top-1/2 border-t border-ink" />
          </span>
          {`${CONFIDENCE} interval (Wilson)`}
        </li>
      </ul>
      <p className="text-ink-muted">
        A gate passes or misses on the measured value alone. Where the interval crosses the target,
        the sample is too small to settle the question.
      </p>
    </div>
  );
}
