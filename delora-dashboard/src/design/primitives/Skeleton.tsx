/**
 * Skeleton: a muted placeholder block while data loads. Purely visual (aria-hidden); the
 * surrounding region announces loading with role="status".
 *
 *   <Skeleton className="h-6 w-24" />
 */
import { cn } from "../../lib/cn";

export function Skeleton({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("block animate-pulse rounded-sm bg-surface-sunken", className)}
    />
  );
}
