/**
 * ErrorState: what happened, what to do next, the API's request id (copyable, to quote in a bug
 * report) and a retry button. When the API is unreachable it shows the command that starts it.
 *
 *   {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
 */
import { CircleAlert, RotateCw } from "lucide-react";

import type { ApiError } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { CopyCommand } from "./CopyCommand";

/** What the reader can do about an API answer, or null when the API's own text already says it. */
export function nextStep(status: number, offline: boolean): string | null {
  if (offline) return "Start the API with this command, then retry.";
  if (status === 401) return "Sign in again to continue.";
  if (status === 403) return "Ask an Admin for a role that may do this.";
  if (status === 404) return "Check the run and the round in the top bar.";
  if (status === 429) return "Wait a moment, then retry.";
  if (status >= 500) return "Retry. If it happens again, look for the request id in the API's log.";
  return null;
}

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
  const next = api === null ? null : nextStep(api.status, api.offline);
  return (
    <div role="alert" className="flex items-start gap-3 py-4">
      <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-block" />
      <div className="flex min-w-0 flex-col items-start gap-2">
        <div>
          <p className="text-base font-semibold">{title ?? api?.title ?? "Something went wrong"}</p>
          <p className="text-base break-words text-ink-muted">{api?.detail ?? error.message}</p>
          {next !== null && <p className="text-base text-ink">{next}</p>}
        </div>
        {api?.offline === true && <CopyCommand command="make api" />}
        {onRetry && (
          <Button size="sm" onClick={onRetry}>
            <RotateCw aria-hidden className="size-4" />
            Retry
          </Button>
        )}
        {api?.requestId != null && (
          <p className="text-xs text-ink-muted">
            Request id <code className="font-mono text-ink select-all">{api.requestId}</code>
          </p>
        )}
      </div>
    </div>
  );
}
