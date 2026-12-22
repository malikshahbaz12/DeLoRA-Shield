/**
 * Live events client (I-18) for WS /api/v1/ws/events (docs/architecture/TELEMETRY_EVENTS.md).
 *
 * - Reconnects with backoff: 1 s, doubling, capped at 30 s; resets after a successful connect.
 * - Tracks the last seq and reconnects with ?since_seq=<last> so missed events are replayed.
 * - On a gap in seq or a "resync" event it invalidates the queries the missed events could have
 *   changed. Events only ever trigger refetches; numbers are never copied from an event into a
 *   query cache, so everything on screen still comes from a REST response (ADR-008).
 */
import type { QueryClient } from "@tanstack/react-query";

import { apiBaseUrl } from "./client";
import { keys } from "./queries";

export type EventType =
  | "round.started"
  | "client.validated"
  | "stage1.completed"
  | "verdict.issued"
  | "round.completed"
  | "lab.job.progress"
  | "lab.job.finished"
  | "chain.status.changed"
  | "studio.session.started"
  | "studio.round.completed"
  | "studio.node.added"
  | "studio.node.changed"
  | "studio.node.removed"
  | "studio.session.finished"
  | "resync";

export interface DeloraEvent {
  schema_version: string;
  type: EventType;
  seq: number;
  ts: string;
  experiment: string | null;
  round: string | null;
  payload: Record<string, unknown>;
}

export type ConnectionStatus = "connecting" | "live" | "reconnecting" | "offline";

export const BACKOFF_START_MS = 1_000;
export const BACKOFF_MAX_MS = 30_000;
/** After this many failed attempts in a row the indicator says "Offline" (it keeps retrying). */
export const OFFLINE_AFTER = 3;
export const EVENT_BUFFER = 50;

export function nextBackoff(current: number): number {
  return Math.min(current * 2, BACKOFF_MAX_MS);
}

export function eventsUrl(sinceSeq: number | null): string {
  const configured = apiBaseUrl();
  // Same-origin deployments (VITE_API_URL=/) open the socket on the page's own host.
  const httpBase = configured === "" ? window.location.origin : configured;
  const base = httpBase.replace(/^http/, "ws");
  return `${base}/api/v1/ws/events${sinceSeq === null ? "" : `?since_seq=${String(sinceSeq)}`}`;
}

function isEvent(value: unknown): value is DeloraEvent {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.type === "string" && typeof v.seq === "number";
}

/** Which queries an event can make stale. Exported for tests. */
export function invalidationsFor(event: DeloraEvent): (readonly unknown[])[] {
  const exp = event.experiment;
  switch (event.type) {
    case "round.started":
      return exp ? [keys.experiments(), keys.rounds(exp)] : [keys.experiments()];
    case "round.completed":
    case "stage1.completed":
      return exp
        ? [keys.experiments(), keys.experiment(exp), keys.results()]
        : [keys.experiments(), keys.results()];
    case "lab.job.progress":
      return [keys.labJobs()];
    case "lab.job.finished":
      return [keys.labJobs(), keys.experiments()];
    case "chain.status.changed":
      return [keys.chain(), keys.system()];
    case "studio.session.started":
      return [keys.sessions()];
    case "studio.round.completed":
    case "studio.session.finished":
    case "studio.node.added":
    case "studio.node.changed":
    case "studio.node.removed": {
      // keys.session(id) is a prefix of the session's rounds, scoreboard and timeline keys.
      const id = typeof event.payload.session_id === "string" ? event.payload.session_id : null;
      const out: (readonly unknown[])[] = [keys.sessions()];
      if (id !== null) out.push(keys.session(id));
      if (event.type === "studio.round.completed") {
        out.push(keys.experiments());
        // the attack monitor reads the designated roles, stored after the round's files
        if (exp) out.push(keys.attacks(exp));
      }
      return out;
    }
    case "resync":
      return [[]]; // everything
    default:
      return [];
  }
}

export interface EventsClientOptions {
  queryClient: QueryClient;
  onStatus: (status: ConnectionStatus) => void;
  onEvent: (event: DeloraEvent) => void;
  /** Injected in tests. */
  createSocket?: (url: string) => WebSocket;
  setTimer?: (fn: () => void, ms: number) => number;
  clearTimer?: (id: number) => void;
}

export class EventsClient {
  private socket: WebSocket | null = null;
  private lastSeq: number | null = null;
  private backoff = BACKOFF_START_MS;
  private failures = 0;
  private timer: number | null = null;
  private stopped = false;
  private readonly opts: Required<EventsClientOptions>;

  constructor(options: EventsClientOptions) {
    this.opts = {
      createSocket: (url) => new WebSocket(url),
      setTimer: (fn, ms) => window.setTimeout(fn, ms),
      clearTimer: (id) => {
        window.clearTimeout(id);
      },
      ...options,
    };
  }

  get seq(): number | null {
    return this.lastSeq;
  }

  start(): void {
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    if (this.timer !== null) this.opts.clearTimer(this.timer);
    this.timer = null;
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      socket.onclose = null;
      socket.onerror = null;
      socket.onmessage = null;
      socket.close();
    }
  }

  private connect(): void {
    if (this.stopped) return;
    this.opts.onStatus(
      this.failures === 0 && this.lastSeq === null
        ? "connecting"
        : this.failures >= OFFLINE_AFTER
          ? "offline"
          : "reconnecting",
    );
    let socket: WebSocket;
    try {
      socket = this.opts.createSocket(eventsUrl(this.lastSeq));
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;
    socket.onopen = () => {
      this.failures = 0;
      this.backoff = BACKOFF_START_MS;
      this.opts.onStatus("live");
    };
    socket.onmessage = (message: MessageEvent) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(String(message.data));
      } catch {
        return;
      }
      if (isEvent(parsed)) this.handle(parsed);
    };
    socket.onclose = () => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.scheduleReconnect();
    };
    socket.onerror = () => {
      socket.close();
    };
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    this.failures += 1;
    this.opts.onStatus(this.failures >= OFFLINE_AFTER ? "offline" : "reconnecting");
    const delay = this.backoff;
    this.backoff = nextBackoff(this.backoff);
    this.timer = this.opts.setTimer(() => {
      this.timer = null;
      this.connect();
    }, delay);
  }

  /** Exposed for tests. */
  handle(event: DeloraEvent): void {
    const qc = this.opts.queryClient;
    const gap = this.lastSeq !== null && event.type !== "resync" && event.seq > this.lastSeq + 1;
    if (event.type === "resync" || gap) {
      // Events were missed: anything could be stale.
      void qc.invalidateQueries();
    } else {
      for (const key of invalidationsFor(event)) {
        void qc.invalidateQueries({ queryKey: key });
      }
    }
    if (event.type === "resync") {
      const latest = event.payload.latest_seq;
      this.lastSeq = typeof latest === "number" ? latest : event.seq;
    } else if (this.lastSeq === null || event.seq > this.lastSeq) {
      this.lastSeq = event.seq;
    }
    this.opts.onEvent(event);
  }
}
