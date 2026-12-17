/**
 * ErrorState: what failed, the API's request id (quote it in a bug report) and a retry button.
 * When the API is unreachable it says how to start it.
 *
 *   {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
 */
import { RotateCw } from "lucide-react";

import type { ApiError } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { CopyCommand } from "./CopyCommand";

export function ErrorState({
  error,
  onRetry,
  title,
}: {
  error: ApiError | Error;
  onRetry?: () => void;
  title?: string;
}) {
  const api = "requestId" in error ? error : null;
  return (
    <div role="alert" className="flex flex-col items-start gap-2 py-4">
      <p className="text-md font-medium">{title ?? api?.title ?? "Something went wrong"}</p>
      <p className="text-base text-ink-muted">{api?.detail ?? error.message}</p>
      {api?.offline === true && <CopyCommand command="make api" />}
      {api?.requestId != null && (
        <p className="text-sm text-ink-muted">
          Request id <code className="font-mono text-ink">{api.requestId}</code>
        </p>
      )}
      {onRetry && (
        <Button size="sm" onClick={onRetry}>
          <RotateCw aria-hidden className="size-4" />
          Retry
        </Button>
      )}
    </div>
  );
}
