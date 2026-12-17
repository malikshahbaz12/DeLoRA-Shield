/** Live-events connection: a dot plus the words "Live", "Reconnecting" or "Offline" (never colour alone). */
import { useLiveEvents } from "../../app/EventsProvider";
import { cn } from "../../lib/cn";

const LABEL = {
  live: "Live",
  connecting: "Connecting",
  reconnecting: "Reconnecting",
  offline: "Offline",
} as const;

export function LiveIndicator() {
  const { status } = useLiveEvents();
  return (
    <span
      role="status"
      aria-label={`Live events: ${LABEL[status]}`}
      className="inline-flex items-center gap-1.5 text-sm"
    >
      <span
        aria-hidden
        className={cn(
          "size-2 rounded-full",
          status === "live" && "bg-allow",
          (status === "connecting" || status === "reconnecting") && "bg-quarantine",
          status === "offline" && "bg-reject",
        )}
      />
      <span className={status === "live" ? "text-ink" : "text-ink-muted"}>{LABEL[status]}</span>
    </span>
  );
}
