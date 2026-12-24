/**
 * The marks of the chain page's two drawings: the life of a round as an explanation (RoundLife.tsx)
 * and the strands of a real one (StrandTable.tsx). A bare line is free stake, a line in a sleeve is
 * locked stake; a hollow dot is a hash, a solid one an update that was shown. They are drawn around
 * the point 0,0, in px.
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { VERDICTS, type Verdict } from "../../lib/verdicts";
import { Mark2D } from "../spectral/Shapes2D";

export const SLEEVE_PX = 9;

export const Sent = () => <circle r={5} strokeWidth={1.5} className="fill-surface stroke-ink" />;
export const Shown = () => <circle r={5.5} strokeWidth={1.5} className="fill-ink stroke-surface" />;
export const Judged = ({ verdict, hollow = false }: { verdict: Verdict; hollow?: boolean }) => (
  <Mark2D
    verdict={verdict}
    x={0}
    y={0}
    r={5.5}
    fill={
      hollow
        ? "var(--ds-surface)"
        : verdict === "ALLOW"
          ? "var(--ds-ink-subtle)"
          : `var(${VERDICTS[verdict].cssVar})`
    }
    stroke={hollow ? `var(${VERDICTS[verdict].cssVar})` : "var(--ds-surface)"}
  />
);
export const Cross = () => (
  <path d="M-4 -4L4 4M4 -4L-4 4" strokeWidth={1.75} className="fill-none stroke-block" />
);

/** One mark of the key, on a strand of its own. */
function Mark({ children, name }: { children: ReactNode; name: string }) {
  return (
    <li className="flex items-center gap-1.5">
      <svg aria-hidden width="16" height="16" className="shrink-0">
        {children}
      </svg>
      {name}
    </li>
  );
}
const Centre = ({ children }: { children: ReactNode }) => (
  <g transform="translate(8 8)">{children}</g>
);

export function MarksKey({ framed = true }: { framed?: boolean }) {
  const upright = { x1: 8, x2: 8, y1: 0, y2: 16 };
  return (
    <ul
      aria-label="Marks"
      className={cn(
        "flex flex-wrap gap-x-5 gap-y-1.5 px-6 py-3 text-xs text-ink-muted",
        framed && "border-t border-border",
      )}
    >
      <Mark name="stake is free">
        <line {...upright} strokeWidth={1.5} className="stroke-ink-subtle" />
      </Mark>
      <Mark name="stake is locked">
        <line {...upright} strokeWidth={SLEEVE_PX} className="stroke-border-strong" />
        <line {...upright} strokeWidth={SLEEVE_PX - 2} className="stroke-surface" />
        <line {...upright} strokeWidth={1.5} className="stroke-ink-subtle" />
      </Mark>
      <Mark name="hash sent">
        <Centre>
          <Sent />
        </Centre>
      </Mark>
      <Mark name="update shown">
        <Centre>
          <Shown />
        </Centre>
      </Mark>
      {(["ALLOW", "QUARANTINE", "BLOCK"] as const).map((verdict) => (
        <Mark key={verdict} name={VERDICTS[verdict].label}>
          <Centre>
            <Judged verdict={verdict} />
          </Centre>
        </Mark>
      ))}
      <Mark name="burned">
        <Centre>
          <Cross />
        </Centre>
      </Mark>
    </ul>
  );
}
