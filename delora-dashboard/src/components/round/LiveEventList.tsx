/**
 * The last 20 live events, newest first, in a polite live region. New rows are highlighted for
 * 1 s unless the user prefers reduced motion. Shows event metadata only.
 */
import { useEffect, useState } from "react";

import type { DeloraEvent } from "../../api/events";
import { useLiveEvents } from "../../app/EventsProvider";
import { cn } from "../../lib/cn";
import { formatTime } from "../../lib/format";
import { VerdictBadge } from "../shared/VerdictBadge";

const SHOWN = 20;
const HIGHLIGHT_MS = 1000;

function describe(e: DeloraEvent): string {
  const p = e.payload;
  const client = typeof p.client_id === "string" ? p.client_id : null;
  switch (e.type) {
    case "round.started":
      return `${e.round ?? "round"} started`;
    case "client.validated":
      return `${client ?? "client"} ${p.passed === true ? "passed" : "failed"} Stage 0`;
    case "stage1.completed":
      return `${e.round ?? "round"} Stage 1 completed`;
    case "verdict.issued":
      return `${client ?? "client"} verdict`;
    case "round.completed":
      return `${e.round ?? "round"} completed`;
    case "round.aggregated":
      return `${e.round ?? "round"} merged`;
    case "results.updated":
      return typeof p.results_file === "string" ? `${p.results_file} written` : "new results";
    case "lab.job.progress":
      return typeof p.message === "string" ? p.message : "lab progress";
    case "lab.job.finished":
      return `lab job ${typeof p.status === "string" ? p.status : "finished"}`;
    case "chain.status.changed":
      return "chain status changed";
    case "studio.session.started":
      return "Studio session started";
    case "studio.round.completed":
      return `Studio round ${typeof p.round_index === "number" ? String(p.round_index) : ""} completed`;
    case "studio.node.added":
    case "studio.node.changed":
    case "studio.node.removed":
      return `Studio node ${typeof p.node_id === "string" ? p.node_id : ""} ${e.type.slice("studio.node.".length)}`;
    case "studio.session.finished":
      return `Studio session ${typeof p.status === "string" ? p.status : "finished"}`;
    case "resync":
      return "events resynchronised";
  }
}

/** matchMedia is missing in some environments (jsdom, old embedded browsers). */
function reducedMotionQuery(): MediaQueryList | undefined {
  return (window as Partial<Window>).matchMedia?.("(prefers-reduced-motion: reduce)");
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() => reducedMotionQuery()?.matches ?? false);
  useEffect(() => {
    const mq = reducedMotionQuery();
    if (!mq) return;
    const on = () => {
      setReduced(mq.matches);
    };
    mq.addEventListener("change", on);
    return () => {
      mq.removeEventListener("change", on);
    };
  }, []);
  return reduced;
}

export function LiveEventList() {
  const { events, status } = useLiveEvents();
  const reduced = useReducedMotion();
  const [expired, setExpired] = useState<number | null>(null);
  const newest = events[0]?.seq ?? null;
  const fresh = newest !== null && !reduced && expired !== newest ? newest : null;
  useEffect(() => {
    if (newest === null || reduced) return;
    const t = window.setTimeout(() => {
      setExpired(newest);
    }, HIGHLIGHT_MS);
    return () => {
      window.clearTimeout(t);
    };
  }, [newest, reduced]);
  const shown = events.slice(0, SHOWN);
  return (
    <div>
      <ol aria-live="polite" aria-label="Live events" className="divide-y divide-border">
        {shown.map((e) => {
          const time = formatTime(e.ts);
          return (
            <li
              key={`${String(e.seq)}-${e.type}`}
              className={cn(
                "flex items-center gap-2 py-1.5 text-sm transition-colors",
                fresh === e.seq && "bg-surface-sunken",
              )}
            >
              <time
                dateTime={e.ts}
                title={time.utc}
                className="shrink-0 font-mono text-xs text-ink-muted"
              >
                {time.local.split(", ").at(-1)}
              </time>
              <span className="min-w-0 flex-1 truncate">
                <span className="font-mono text-xs text-ink-muted">{e.type}</span> {describe(e)}
                {e.experiment !== null && (
                  <span className="text-ink-muted"> in {e.experiment}</span>
                )}
              </span>
              {e.type === "verdict.issued" && typeof e.payload.verdict === "string" && (
                <VerdictBadge verdict={e.payload.verdict} size="sm" />
              )}
            </li>
          );
        })}
      </ol>
      {shown.length === 0 && (
        <p className="py-2 text-sm text-ink-muted">
          {status === "live"
            ? "Connected. Events appear here when a round runs (for example a Detection Lab job)."
            : "Not connected to the events stream; the page still updates on refresh."}
        </p>
      )}
    </div>
  );
}
