/**
 * Whether the page is current: a dot plus the word "Live", "Paused", "Reconnecting" or "Offline"
 * (never colour alone), the time of the API's last answer, and a button that pauses every
 * automatic update until the reader continues (WCAG 2.2.2).
 */
import { useQueryClient } from "@tanstack/react-query";
import { Pause, Play } from "lucide-react";
import { useCallback, useSyncExternalStore } from "react";

import { REFRESH_MS, useLiveEvents } from "../../app/EventsProvider";
import { IconButton } from "../../design/primitives/IconButton";
import { cn } from "../../lib/cn";
import { formatClock, formatCount, formatDurationMs } from "../../lib/format";
import { barField } from "./barField";

/** The state of the live connection in words. */
export const LIVE_LABEL = {
  live: "Live",
  connecting: "Connecting",
  reconnecting: "Reconnecting",
  offline: "Offline",
} as const;

/** When the API last answered any request of this page, in ms since 1970 (0 before the first). */
function useLastAnswer(): number {
  const cache = useQueryClient().getQueryCache();
  return useSyncExternalStore(
    useCallback((onChange) => cache.subscribe(onChange), [cache]),
    () => cache.getAll().reduce((t, q) => Math.max(t, q.state.dataUpdatedAt), 0),
  );
}

/** The state in a word, and what it means for the page. */
export function useLiveState() {
  const { status, paused, waiting } = useLiveEvents();
  const answered = useLastAnswer();
  const clock = answered === 0 ? "" : formatClock(answered);
  return {
    clock,
    label: paused ? "Paused" : LIVE_LABEL[status],
    sentence: paused
      ? `The page stands still since ${clock}. ${formatCount(waiting)} events have arrived.`
      : status === "live"
        ? `The page updates by itself. Last answer from the API at ${clock}.`
        : `No event stream; the page asks the API every ${formatDurationMs(REFRESH_MS.withoutEvents)}. Last answer at ${clock}.`,
  };
}

export function LiveIndicator() {
  const { status, paused, setPaused } = useLiveEvents();
  const { label, clock, sentence } = useLiveState();
  return (
    <span className={cn(barField, "gap-1 pr-1")}>
      <span
        role="status"
        aria-label={`Live events: ${label}`}
        title={sentence}
        className="inline-flex items-center gap-1.5"
      >
        <span
          aria-hidden
          className={cn(
            "size-2 rounded-full",
            paused
              ? "border border-ink-muted"
              : {
                  live: "bg-allow",
                  connecting: "bg-quarantine",
                  reconnecting: "bg-quarantine",
                  offline: "bg-reject",
                }[status],
          )}
        />
        <span className={status === "live" && !paused ? "text-ink" : "text-ink-muted"}>
          {label}
        </span>
        {clock !== "" && (
          <span className="hidden font-mono text-xs text-ink-muted tabular @min-[1500px]:inline">
            {clock}
          </span>
        )}
      </span>
      <IconButton
        size="sm"
        icon={paused ? Play : Pause}
        label={paused ? "Continue live updates" : "Pause live updates"}
        onClick={() => {
          setPaused(!paused);
        }}
      />
    </span>
  );
}
