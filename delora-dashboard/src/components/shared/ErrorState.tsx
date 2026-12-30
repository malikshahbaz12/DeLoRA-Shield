/**
 * ErrorState: what happened, what to do next, the API's request id (copyable, to quote in a bug
 * report) and a retry button. When the API is unreachable it shows the command that starts it.
 *
 *   {query.isError && <ErrorState error={query.error} onRetry={useRetryFailed()} />}
 */
import { CircleAlert, RotateCw } from "lucide-react";

import type { ApiError } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { ButtonLink } from "./ButtonLink";
import { CopyCommand } from "./CopyCommand";

/** What can be deleted, or named wrongly in a link, and does not stand in the top bar. */
const GONE = new Set([
  "scenario-not-found",
  "session-not-found",
  "comparison-not-found",
  "unknown-live-run",
  "unknown-job",
  "node-not-found",
  "user-not-found",
]);

/** Where the others of its kind stand. */
const OTHERS: Partial<Record<string, { to: string; label: string }>> = {
  "scenario-not-found": { to: "/studio?mode=scenarios", label: "Show all scenarios" },
  "session-not-found": { to: "/studio?mode=sessions", label: "Show all sessions" },
  "comparison-not-found": { to: "/studio?mode=comparisons", label: "Show all comparisons" },
};

/** What the reader can do about an API answer, or null when the API's own text already says it. */
export function nextStep(status: number, offline: boolean, slug = ""): string | null {
  if (offline) return "Start the API with this command, then retry.";
  if (status === 401) return "Sign in again to continue.";
  if (status === 403) return "Ask an Admin for a role that may do this.";
  if (status === 404 && GONE.has(slug))
    return "It may have been deleted, or the link is incomplete.";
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
  const next = api === null ? null : nextStep(api.status, api.offline, api.slug);
  const others = api?.status === 404 ? OTHERS[api.slug] : undefined;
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
        {others && <ButtonLink to={others.to}>{others.label}</ButtonLink>}
        {/* Asking again for something that is gone helps nobody. */}
        {onRetry && !others && (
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
