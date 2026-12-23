/**
 * Station: the mark of one phase on a track. Solid: it ran; a dot in a ring: the round is here;
 * crossed: it was skipped; dashed: not built or not deployed yet. Ink only, because a phase is not
 * a verdict; the words beside it say the same.
 *
 *   <Station state="done" />
 */
import { cn } from "../../lib/cn";

export type PhaseState = "done" | "active" | "pending" | "skipped" | "not-available";

export function Station({ state, className }: { state: PhaseState; className?: string }) {
  const built = state !== "not-available";
  return (
    <svg
      width="16"
      height="16"
      aria-hidden
      className={cn("relative block shrink-0 bg-surface", className)}
    >
      <circle
        cx={8}
        cy={8}
        r={5}
        strokeWidth={1.5}
        strokeDasharray={built ? undefined : "2.4 2"}
        className={cn(
          state === "done" ? "fill-ink stroke-ink" : "fill-surface",
          state !== "done" && (built ? "stroke-ink-muted" : "stroke-ink-subtle"),
        )}
      />
      {state === "skipped" && (
        <line x1={3} x2={13} y1={13} y2={3} strokeWidth={1.5} className="stroke-ink-muted" />
      )}
      {state === "active" && <circle cx={8} cy={8} r={2} className="fill-ink" />}
    </svg>
  );
}
