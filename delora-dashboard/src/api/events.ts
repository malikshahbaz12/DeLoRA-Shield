/**
 * Live events client (I-18) for WS /api/v1/ws/events (docs/architecture/TELEMETRY_EVENTS.md).
 *
 * - Reconnects with backoff: 1 s, doubling, capped at 30 s; resets after a successful connect.
 *   Any answer of the API in the meantime (the page keeps asking) means it is back: retry() then
 *   connects at once.
 * - Tracks the last seq and reconnects with ?since_seq=<last> so missed events are replayed.
 * - On a gap in seq, a "resync" event, or a first connection that needed more than one try, it
 *   refetches everything the page shows. Events only ever trigger refetches; numbers are never
 *   copied from an event into a query cache, so everything on screen still comes from a REST
 *   response (ADR-008).
 * - A round reports every client within the same second: each query refetches at once, then at most
 *   every REFETCH_WINDOW_MS while more events arrive for it.
 * - A request under way is never interrupted; its query is asked for once more after the answer. So
 *   a page keeps up even when rounds finish faster than the API answers, and no event is lost.
 * - Paused (the reader's choice), it only counts; continuing refetches everything.
 */
import type { QueryClient, QueryKey } from "@tanstack/react-query";

import { apiBaseUrl } from "./client";
import { keys } from "./queries";

export type EventType =
  | "round.started"
  | "client.validated"
  | "stage1.completed"
  | "verdict.issued"
  | "round.completed"
  | "round.aggregated"
  | "round.measured"
  | "results.updated"
  | "lab.job.progress"
  | "lab.job.finished"
  | "chain.status.changed"
  | "chain.round.updated"
  | "chain.slash.executed"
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
export const REFETCH_WINDOW_MS = 250;

/** Runs `fn` for a key at once, then at most once per window while calls for that key go on. */
export function oncePerWindow(fn: (key: QueryKey) => void, ms: number): (key: QueryKey) => void {
  const again = new Map<string, boolean>();
  return function touch(key: QueryKey) {
    const id = JSON.stringify(key);
    if (again.has(id)) {
      again.set(id, true);
      return;
    }
    again.set(id, false);
    fn(key);
    window.setTimeout(() => {
      const more = again.get(id) === true;
      again.delete(id);
      if (more) touch(key);
    }, ms);
  };
}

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

/** The keys that no other key of the list covers: each query is asked for once per event. */
function outermost(all: readonly QueryKey[]): QueryKey[] {
  const covers = (a: QueryKey, b: QueryKey) =>
    a.length < b.length && a.every((part, i) => part === b[i]);
  return all.filter((key) => !all.some((other) => covers(other, key)));
}

/** Which queries an event can make stale. Exported for tests. */
export function invalidationsFor(event: DeloraEvent): (readonly unknown[])[] {
  const exp = event.experiment;
  switch (event.type) {
    case "round.started":
      return exp
        ? [keys.experiments(), keys.rounds(exp), keys.lineages(exp), keys.attacks(exp)]
        : [keys.experiments()];
    case "round.completed":
    case "stage1.completed":
      return exp
        ? [keys.experiments(), keys.experiment(exp), keys.results()]
        : [keys.experiments(), keys.results()];
    case "verdict.issued":
      return exp ? [keys.auditLog(exp)] : [];
    case "round.aggregated":
      return exp && event.round ? [keys.round(exp, event.round), keys.lineages(exp)] : [];
    case "round.measured":
      return exp && event.round
        ? [keys.round(exp, event.round), keys.lineages(exp), keys.attacks(exp)]
        : [];
    case "results.updated":
      return [keys.results()];
    case "lab.job.progress":
      return [keys.labJobs()];
    case "lab.job.finished":
      return [keys.labJobs(), keys.experiments()];
    case "chain.status.changed":
      return [keys.chain(), keys.system()];
    case "chain.round.updated":
    case "chain.slash.executed": {
      const out: (readonly unknown[])[] = [keys.ledger(), keys.chainReads()];
      // the attack monitor counts settled rounds and slashed stake
      const settled = event.type === "chain.slash.executed" || event.payload.phase === "finalized";
      if (exp && settled) out.push(keys.attacks(exp));
      return out;
    }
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
  private isPaused = false;
  /** Queries (by hash) to ask for once more when the request under way has been answered. */
  private readonly again = new Set<string>();
  private unwatch: (() => void) | null = null;
  private readonly touch: (key: QueryKey) => void;
  private readonly opts: Required<EventsClientOptions>;

  constructor(options: EventsClientOptions) {
    this.touch = oncePerWindow((queryKey) => {
      this.refetch(queryKey);
    }, REFETCH_WINDOW_MS);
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

  /** While paused events refetch nothing; continuing refetches everything once. */
  set paused(value: boolean) {
    const resumed = this.isPaused && !value;
    this.isPaused = value;
    if (resumed) this.refetch();
  }

  start(): void {
    this.stopped = false;
    this.unwatch ??= this.askAgainAfterAnswers();
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.unwatch?.();
    this.unwatch = null;
    this.again.clear();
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

  /** The API has just answered a request: connect now instead of at the end of the pause. */
  retry(): void {
    if (this.timer === null) return; // connected, connecting or stopped
    this.opts.clearTimer(this.timer);
    this.timer = null;
    this.connect();
  }

  /**
   * Asks the API again for what a key covers, or for everything. A request under way is not
   * interrupted: while rounds finish faster than the API answers, it would never arrive, and the
   * API works on an interrupted request all the same. It may have been sent before the event, so
   * its query is asked for once more after the answer.
   */
  private refetch(queryKey?: QueryKey): void {
    if (this.isPaused || this.stopped) return; // a window that was still open
    const { queryClient } = this.opts;
    const what = queryKey === undefined ? undefined : { queryKey };
    const busy = queryClient
      .getQueryCache()
      .findAll({ ...what, type: "active", fetchStatus: "fetching" });
    if (busy.length === 0) {
      void (what ? queryClient.invalidateQueries(what) : queryClient.invalidateQueries());
      return;
    }
    const underWay = new Set(busy.map((q) => q.queryHash));
    for (const hash of underWay) this.again.add(hash);
    void queryClient.invalidateQueries({
      ...what,
      predicate: (q) => !underWay.has(q.queryHash),
    });
  }

  private askAgainAfterAnswers(): () => void {
    const { queryClient } = this.opts;
    return queryClient.getQueryCache().subscribe(({ type, query }) => {
      if (type === "removed") this.again.delete(query.queryHash);
      if (type !== "updated" || query.state.fetchStatus !== "idle") return;
      if (!this.again.delete(query.queryHash) || this.isPaused) return;
      const queryKey = query.queryKey as QueryKey;
      queueMicrotask(() => void queryClient.invalidateQueries({ queryKey, exact: true }));
    });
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
      // Never saw an event, so the API cannot tell what was missed while it was away.
      if (this.failures > 0 && this.lastSeq === null && !this.isPaused) {
        this.refetch();
      }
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
    const gap = this.lastSeq !== null && event.type !== "resync" && event.seq > this.lastSeq + 1;
    if (!this.isPaused) {
      // After a gap anything could be stale.
      if (event.type === "resync" || gap) this.refetch();
      else outermost(invalidationsFor(event)).forEach(this.touch);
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
