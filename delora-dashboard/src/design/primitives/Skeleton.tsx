/**
 * Skeletons: muted blocks in the shape of the content they stand for, so nothing jumps when the
 * data arrives. `Skeleton` is one block; `TableSkeleton`, `ChartSkeleton` and `TextSkeleton` keep
 * the final layout and announce "Loading" to screen readers.
 *
 *   <TableSkeleton rows={10} columns={5} />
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

/** Three lines of text; the default while a panel loads. */
export function TextSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="space-y-2">
      <Skeleton className="h-5 w-1/3" />
      <Skeleton className="h-5 w-2/3" />
      <Skeleton className="h-5 w-1/2" />
    </div>
  );
}

/** Widths of the text in a row, so that the rows do not look like a grid of equal blocks. */
const CELL_WIDTHS = ["w-20", "w-16", "w-24", "w-12", "w-16", "w-10"] as const;

/** A table's header and rows at the real row height. Edge to edge, like the table itself. */
export function TableSkeleton({
  rows = 5,
  columns = 4,
  className,
}: {
  rows?: number;
  columns?: number;
  className?: string;
}) {
  return (
    <div role="status" aria-label="Loading" className={className}>
      <div className="h-9 border-b border-border-strong" />
      {Array.from({ length: rows }, (_, r) => (
        <div
          key={r}
          className="flex h-row items-center gap-6 border-b border-border px-4 last:border-b-0"
        >
          {Array.from({ length: columns }, (_, c) => (
            <span key={c} className="min-w-0 flex-1">
              <Skeleton
                className={cn("h-3 max-w-full", CELL_WIDTHS[(r + c) % CELL_WIDTHS.length])}
              />
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}

/** A chart's frame at its final height. */
export function ChartSkeleton({ height, className }: { height: number; className?: string }) {
  return (
    <div role="status" aria-label="Loading" className={className}>
      <Skeleton className="mb-3 h-5 w-1/3" />
      <span
        aria-hidden
        style={{ height }}
        className="block animate-pulse border-b border-l border-border-strong bg-surface-sunken"
      />
    </div>
  );
}
