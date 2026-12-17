/**
 * The one visual treatment for simulated data (PRODUCTION ADDENDUM): ink text on surface-sunken
 * with a 1 px dashed border-strong outline and the word "Simulated". It never has a colour of
 * its own, so it cannot be confused with a verdict.
 *
 *   <SimulatedTag />            -> "Simulated"
 *   <SimulatedTag label="Synthetic" />
 */
import { cn } from "../../lib/cn";

export const simulatedOutline =
  "border border-dashed border-border-strong bg-surface-sunken text-ink";

export function SimulatedTag({
  label = "Simulated",
  title,
  className,
}: {
  label?: string;
  title?: string;
  className?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex h-6 shrink-0 items-center rounded-sm px-2 text-xs font-medium whitespace-nowrap",
        simulatedOutline,
        className,
      )}
    >
      {label}
    </span>
  );
}
