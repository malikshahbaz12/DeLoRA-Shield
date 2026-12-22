/**
 * RoleMix: a network drawn as its nodes, one ring each, twenty to a line, so sizes can be compared
 * by eye. Solid = honest, dashed = malicious, as RoleRing draws them everywhere in the Studio.
 *
 *   <RoleMix honest={12} malicious={8} />   ○○○○○○○○○○○○◌◌◌◌◌◌◌◌
 */
import { formatCount } from "../../lib/format";
import { ROLE_LABEL } from "./RoleRing";

const PER_LINE = 20;
const CELL = 12;
const R = 4;

export function RoleMix({
  honest,
  malicious,
  className,
}: {
  honest: number;
  malicious: number;
  className?: string;
}) {
  const n = honest + malicious;
  if (n === 0) return null;
  const columns = Math.min(PER_LINE, n);
  const lines = Math.ceil(n / PER_LINE);
  return (
    <svg
      role="img"
      aria-label={`${formatCount(honest)} ${ROLE_LABEL.honest.toLowerCase()}, ${formatCount(malicious)} ${ROLE_LABEL.malicious.toLowerCase()}`}
      data-testid="role-mix"
      width={columns * CELL}
      height={lines * CELL}
      className={className}
    >
      {Array.from({ length: n }, (_, i) => (
        <circle
          key={i}
          cx={(i % PER_LINE) * CELL + CELL / 2}
          cy={Math.floor(i / PER_LINE) * CELL + CELL / 2}
          r={R}
          fill="none"
          strokeWidth={1.5}
          className="stroke-ink"
          data-role={i < honest ? "honest" : "malicious"}
          strokeDasharray={i < honest ? undefined : "2.2 2"}
        />
      ))}
    </svg>
  );
}
