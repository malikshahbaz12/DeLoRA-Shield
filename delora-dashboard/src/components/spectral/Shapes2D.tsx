/** 2D marks matching the 3D shapes: circle (sphere), diamond (octahedron), square (cube), triangle (tetrahedron). */
import type { Verdict } from "../../lib/verdicts";

export function Mark2D({
  verdict,
  x,
  y,
  r,
  fill,
  stroke,
}: {
  verdict: Verdict;
  x: number;
  y: number;
  r: number;
  fill: string;
  stroke: string;
}) {
  const common = { fill, stroke, strokeWidth: 1.5 };
  switch (verdict) {
    case "ALLOW":
      return <circle cx={x} cy={y} r={r} {...common} />;
    case "QUARANTINE":
      return (
        <polygon
          points={`${String(x)},${String(y - r * 1.25)} ${String(x + r * 1.25)},${String(y)} ${String(x)},${String(y + r * 1.25)} ${String(x - r * 1.25)},${String(y)}`}
          {...common}
        />
      );
    case "BLOCK":
      return <rect x={x - r} y={y - r} width={r * 2} height={r * 2} {...common} />;
    case "REJECT":
      return (
        <polygon
          points={`${String(x)},${String(y - r * 1.2)} ${String(x + r * 1.15)},${String(y + r * 0.9)} ${String(x - r * 1.15)},${String(y + r * 0.9)}`}
          {...common}
        />
      );
  }
}
