/**
 * Owns the single live-events connection (src/api/events.ts) and shares its status and the most
 * recent events. Components subscribe with useLiveEvents() / useEventListener().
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

interface LiveEvents {
  status: ConnectionStatus;
  events: readonly DeloraEvent[];
  subscribe: (listener: (event: DeloraEvent) => void) => () => void;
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
  const listeners = useRef(new Set<(event: DeloraEvent) => void>());

  useEffect(() => {
    if (!enabled) return;
    const client = new EventsClient({
      queryClient,
      onStatus: setStatus,
      onEvent: (event) => {
        setEvents((prev) => [event, ...prev].slice(0, EVENT_BUFFER));
        listeners.current.forEach((l) => {
          l(event);
        });
      },
    });
    client.start();
    return () => {
      client.stop();
    };
  }, [queryClient, enabled]);

  const subscribe = useCallback((listener: (event: DeloraEvent) => void) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  }, []);
  const value = useMemo<LiveEvents>(
    () => ({ status, events, subscribe }),
    [status, events, subscribe],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

const OFFLINE: LiveEvents = { status: "offline", events: [], subscribe: () => () => undefined };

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
