/**
 * Render a query's loading / error / data states uniformly, so every panel shows the same
 * loading skeleton, the same ErrorState (request id + retry) and the same empty handling.
 *
 *   <QueryState query={clients} empty={(d) => d.items.length === 0} emptyView={<EmptyState …/>}>
 *     {(d) => <ClientTable rows={d.items} />}
 *   </QueryState>
 */
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import type { ApiError } from "../../api/client";
import { Skeleton } from "../../design/primitives/Skeleton";
import { formatTime } from "../../lib/format";
import { ErrorState } from "./ErrorState";

export interface QueryStateProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  empty?: (data: T) => boolean;
  emptyView?: ReactNode;
  loadingView?: ReactNode;
  /** Error answers that are a normal state (e.g. 404 not-recorded) rather than a failure. */
  errorView?: (error: ApiError) => ReactNode | undefined;
}

export function QueryState<T>({
  query,
  children,
  empty,
  emptyView,
  loadingView,
  errorView,
}: QueryStateProps<T>) {
  if (query.isPending) {
    return (
      loadingView ?? (
        <div role="status" aria-label="Loading" className="space-y-2">
          <Skeleton className="h-5 w-1/3" />
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-5 w-1/2" />
        </div>
      )
    );
  }
  if (query.isError && query.data !== undefined) {
    // A refetch failed but earlier data exists: keep showing it, marked stale.
    return (
      <div>
        <p
          role="status"
          className="mb-2 inline-flex items-center gap-1 rounded-sm bg-quarantine-bg px-2 py-0.5 text-xs text-text"
        >
          Stale: showing data loaded {formatTime(new Date(query.dataUpdatedAt).toISOString()).local}
          ; {query.error.title}
        </p>
        {children(query.data)}
      </div>
    );
  }
  if (query.isError) {
    const custom = errorView?.(query.error);
    if (custom !== undefined) return <>{custom}</>;
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }
  if (empty?.(query.data) === true) return <>{emptyView}</>;
  return <>{children(query.data)}</>;
}
