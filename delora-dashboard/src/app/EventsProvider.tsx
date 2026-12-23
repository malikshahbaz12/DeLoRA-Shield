/**
 * Keeps the page current. It owns the single live-events connection (src/api/events.ts), shares
 * its status and the most recent events, and asks the API again on a timer: rarely while events
 * arrive (in case one was missed, or a file changed that sends none), every few seconds while the
 * socket is down; the first answer then also brings the socket back. A hidden tab does not ask; it
 * catches up when it is shown again.
 *
 * The reader can pause all of this and continue later (WCAG 2.2.2): `paused` and `setPaused`.
 * Components subscribe with useLiveEvents() / useEventListener().
 */
import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { EVENT_BUFFER, EventsClient, type ConnectionStatus, type DeloraEvent } from "../api/events";
import { setLivePaused } from "../api/pause";

/** How often the page asks again, with and without the events connection. */
export const REFRESH_MS = { live: 30_000, withoutEvents: 5_000 } as const;

interface LiveEvents {
  status: ConnectionStatus;
  events: readonly DeloraEvent[];
  subscribe: (listener: (event: DeloraEvent) => void) => () => void;
  paused: boolean;
  /** Events that arrived while paused. */
  waiting: number;
  setPaused: (paused: boolean) => void;
}

const Ctx = createContext<LiveEvents | null>(null);

export function EventsProvider({
  children,
  enabled = true,
}: {
  children: ReactNode;
  enabled?: boolean;
}) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [events, setEvents] = useState<DeloraEvent[]>([]);
  const [paused, setPausedState] = useState(false);
  const [waiting, setWaiting] = useState(0);
  const listeners = useRef(new Set<(event: DeloraEvent) => void>());
  const connection = useRef<EventsClient | null>(null);

  useEffect(() => {
    if (!enabled) return;
    const client = new EventsClient({
      queryClient,
      onStatus: setStatus,
      onEvent: (event) => {
        setEvents((prev) => [event, ...prev].slice(0, EVENT_BUFFER));
        setWaiting((n) => n + 1);
        listeners.current.forEach((l) => {
          l(event);
        });
      },
    });
    connection.current = client;
    client.start();
    return () => {
      connection.current = null;
      client.stop();
    };
  }, [queryClient, enabled]);

  useEffect(() => {
    if (!enabled || status === "live") return;
    return queryClient.getQueryCache().subscribe((change) => {
      if (change.type === "updated" && change.action.type === "success") {
        connection.current?.retry();
      }
    });
  }, [queryClient, enabled, status]);

  const setPaused = useCallback((value: boolean) => {
    setWaiting(0);
    setPausedState(value);
    setLivePaused(value); // before the refetch below, which plans the next polls
    if (connection.current) connection.current.paused = value;
  }, []);

  useEffect(() => {
    if (!enabled || paused) return;
    const refresh = () => {
      if (document.visibilityState === "hidden") return;
      // A query without data shows its message and a Retry button: asking for it again on a timer
      // would make the panel blink between the message and its loading state.
      // A request under way is recent enough for a timer, so it is not interrupted either.
      void queryClient.invalidateQueries(
        { predicate: (q) => q.state.data !== undefined },
        { cancelRefetch: false },
      );
    };
    const every = status === "live" ? REFRESH_MS.live : REFRESH_MS.withoutEvents;
    const timer = window.setInterval(refresh, every);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [queryClient, enabled, paused, status]);

  const subscribe = useCallback((listener: (event: DeloraEvent) => void) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  }, []);
  const value = useMemo<LiveEvents>(
    () => ({ status, events, subscribe, paused, waiting: paused ? waiting : 0, setPaused }),
    [status, events, subscribe, paused, waiting, setPaused],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

const OFFLINE: LiveEvents = {
  status: "offline",
  events: [],
  subscribe: () => () => undefined,
  paused: false,
  waiting: 0,
  setPaused: () => undefined,
};

export function useLiveEvents(): LiveEvents {
  return useContext(Ctx) ?? OFFLINE;
}

/** Call `listener` for every new event while mounted. */
export function useEventListener(listener: (event: DeloraEvent) => void): void {
  const { subscribe } = useLiveEvents();
  const ref = useRef(listener);
  useEffect(() => {
    ref.current = listener;
  });
  useEffect(
    () =>
      subscribe((event) => {
        ref.current(event);
      }),
    [subscribe],
  );
}
