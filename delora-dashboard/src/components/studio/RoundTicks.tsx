/**
 * RoundTicks: how far a session has come, one tick per round. Ink = finished, pulsing = running
 * now, grey = still to come. Above FEW rounds the ticks would be too thin to count and become one
 * bar. The words ("Round 3 of 6") stand beside it, so the drawing is hidden from screen readers.
 *
 *   <RoundTicks done={3} total={6} running />
 */
import { cn } from "../../lib/cn";

const FEW = 40;

export function RoundTicks({
  done,
  total,
  running = false,
  className,
}: {
  done: number;
  total: number;
  running?: boolean;
  className?: string;
}) {
  if (total <= 0) return null;
  if (total > FEW) {
    return (
      <span
        aria-hidden
        data-testid="round-ticks"
        className={cn("track block h-1 bg-border", className)}
      >
        <span
          className="block h-full bg-ink-subtle transition-[width] duration-200"
          style={{ width: `${String((Math.min(done, total) / total) * 100)}%` }}
        />
      </span>
    );
  }
  return (
    <span aria-hidden data-testid="round-ticks" className={cn("flex h-1 gap-0.5", className)}>
      {Array.from({ length: total }, (_, i) => (
        <span
          key={i}
          data-state={i < done ? "done" : running && i === done ? "running" : "left"}
          className={cn(
            "min-w-0.5 flex-1 transition-colors duration-200",
            i < done
              ? "bg-ink-subtle"
              : running && i === done
                ? "animate-pulse bg-ink-muted"
                : "track bg-border-strong",
          )}
        />
      ))}
    </span>
  );
}
