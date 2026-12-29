/**
 * Render a query's loading / error / data states uniformly, so every panel shows the same
 * ErrorState (request id, and a Retry for all that failed on the page), the same empty handling and
 * a loading state. Pass `loadingView`
 * (TableSkeleton, ChartSkeleton) where the panel's final layout is known, so that nothing jumps.
 *
 *   <QueryState query={clients} empty={(d) => d.items.length === 0} emptyView={<EmptyState …/>}>
 *     {(d) => <ClientTable rows={d.items} />}
 *   </QueryState>
 */
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import type { ApiError } from "../../api/client";
import { useRetryFailed } from "../../api/queries";
import { TextSkeleton } from "../../design/primitives/Skeleton";
import { formatClock, formatTime } from "../../lib/format";
import { ErrorState } from "./ErrorState";

export interface QueryStateProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  empty?: (data: T) => boolean;
  emptyView?: ReactNode;
  loadingView?: ReactNode;
  /** Wraps every state but the data, when the data brings its own panel (a chart in panel form). */
  frame?: (content: ReactNode) => ReactNode;
  /** Error answers that are a normal state (e.g. 404 not-recorded) rather than a failure. */
  errorView?: (error: ApiError) => ReactNode | undefined;
}

/** Says that a refetch failed and what is on screen is the last answer; nothing otherwise. */
export function StaleNote({ query }: { query: UseQueryResult }) {
  if (!query.isError || query.data === undefined) return null;
  const loaded = formatTime(new Date(query.dataUpdatedAt).toISOString());
  return (
    <p
      role="status"
      title={`Loaded ${loaded.local} (${loaded.utc})`}
      className="mb-2 inline-flex items-center gap-1 rounded-sm bg-quarantine-bg px-2 py-0.5 text-xs text-ink"
    >
      Stale: loaded at {formatClock(query.dataUpdatedAt)}; {query.error.title}
    </p>
  );
}

export function QueryState<T>({
  query,
  children,
  empty,
  emptyView,
  loadingView,
  errorView,
  frame = (content) => content,
}: QueryStateProps<T>) {
  const retry = useRetryFailed();
  if (query.isPending) {
    return <>{frame(loadingView ?? <TextSkeleton />)}</>;
  }
  if (query.isError && query.data !== undefined) {
    // A refetch failed but earlier data exists: keep showing it, marked stale.
    return (
      <div>
        <StaleNote query={query} />
        {children(query.data)}
      </div>
    );
  }
  if (query.isError) {
    const custom = errorView?.(query.error);
    if (custom !== undefined) return <>{frame(custom)}</>;
    return <>{frame(<ErrorState error={query.error} onRetry={retry} />)}</>;
  }
  if (empty?.(query.data) === true) return <>{frame(emptyView)}</>;
  return <>{children(query.data)}</>;
}
