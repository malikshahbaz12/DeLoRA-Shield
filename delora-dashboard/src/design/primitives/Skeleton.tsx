/**
 * Skeletons: grey blocks in the shape of the content they stand for, so nothing jumps when the
 * data arrives. `Skeleton` is one block; `TableSkeleton`, `ChartSkeleton`, `FactsSkeleton` and
 * `TextSkeleton` keep the final layout and announce "Loading" to screen readers. Give a table its
 * own number of rows and columns, and a chart the height it will have.
 *
 *   <TableSkeleton rows={10} columns={5} />
 */
import { cn } from "../../lib/cn";

export function Skeleton({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn("block animate-pulse rounded-sm bg-placeholder", className)} />
  );
}

/** One line of text, for a sentence that depends on what is being read. */
export function LineSkeleton({
  small = false,
  width = "w-96",
  className,
}: {
  /** A line of 16 px (text-xs) instead of 20. */
  small?: boolean;
  width?: string | undefined;
  className?: string;
}) {
  return (
    <span className={cn("flex items-center", small ? "h-4" : "h-5", className)}>
      <Skeleton className={cn("max-w-full", small ? "h-2" : "h-3", width)} />
    </span>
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
  density = "comfortable",
  className,
}: {
  rows?: number;
  columns?: number;
  /** As the table that follows (DataTable). */
  density?: "comfortable" | "compact";
  className?: string;
}) {
  return (
    <div role="status" aria-label="Loading" className={className}>
      <div className="h-9 border-b border-border-strong" />
      {Array.from({ length: rows }, (_, r) => (
        <div
          key={r}
          className={cn(
            "flex items-center gap-6 border-b border-border px-4 last:border-b-0",
            density === "compact" ? "h-row-compact" : "h-row",
          )}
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

/** Names and values, one per line at the real line height (shared/Facts.tsx). */
export function FactsSkeleton({ rows }: { rows: number }) {
  return (
    <div role="status" aria-label="Loading" className="divide-y divide-border">
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex justify-between gap-4 py-1.5">
          <LineSkeleton width={CELL_WIDTHS[r % CELL_WIDTHS.length]} />
          <LineSkeleton width={CELL_WIDTHS[(r + 2) % CELL_WIDTHS.length]} />
        </div>
      ))}
    </div>
  );
}

/** Where a chart's grid lines stand, from the top. */
const GRID = [0, 1, 2, 3] as const;

/** A chart's frame at its final height: its two axes and its grid. */
export function ChartSkeleton({
  height,
  caption = true,
  className,
}: {
  height: number;
  /** The chart brings a line of text above its plot. */
  caption?: boolean;
  className?: string;
}) {
  return (
    <div role="status" aria-label="Loading" className={className}>
      {caption && <Skeleton className="mb-3 h-5 w-1/3" />}
      <span
        aria-hidden
        style={{ height }}
        className="flex animate-pulse flex-col justify-between border-b border-l border-border-strong pb-[25%]"
      >
        {GRID.map((line) => (
          <span key={line} className="h-px bg-placeholder" />
        ))}
      </span>
    </div>
  );
}
