/**
 * The designated role you assigned, drawn as a ring (PRODUCTION ADDENDUM): solid ink = honest,
 * dashed ink = malicious. Never a verdict colour, so a role is never mistaken for a decision.
 * The word is always available to assistive technology and, with `showLabel`, on screen.
 */
import { cn } from "../../lib/cn";
import type { Role } from "./studioForm";

export const ROLE_LABEL: Record<Role, string> = { honest: "Honest", malicious: "Malicious" };

export function RoleRing({
  kind: role,
  size = 14,
  showLabel = false,
  className,
}: {
  kind: Role;
  size?: number;
  showLabel?: boolean;
  className?: string;
}) {
  const r = size / 2 - 1.5;
  return (
    <span className={cn("inline-flex items-center gap-1.5 align-middle", className)}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${String(size)} ${String(size)}`}
        aria-hidden
        data-role={role}
        className="shrink-0"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--color-ink)"
          strokeWidth={1.5}
          strokeDasharray={role === "malicious" ? "2.5 2" : undefined}
        />
      </svg>
      <span className={showLabel ? undefined : "sr-only"}>{ROLE_LABEL[role]}</span>
    </span>
  );
}
