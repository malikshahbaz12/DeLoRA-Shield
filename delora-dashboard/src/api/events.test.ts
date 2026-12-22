import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { body } from "../test/fixtures";
import {
  BACKOFF_MAX_MS,
  BACKOFF_START_MS,
  EventsClient,
  eventsUrl,
  invalidationsFor,
  nextBackoff,
  OFFLINE_AFTER,
  type ConnectionStatus,
  type DeloraEvent,
} from "./events";
import { keys } from "./queries";

// Real events from the API's WebSocket during a recorded lab job, and its real resync answer.
const stream = body("events-lab-job") as DeloraEvent[];
function at(list: readonly DeloraEvent[], i: number): DeloraEvent {
  const e = list[i];
  if (e === undefined) throw new Error(`recorded stream has no event ${String(i)}`);
  return e;
}
const resync = at(body("events-resync") as DeloraEvent[], 0);

function setup() {
  const queryClient = new QueryClient();
  const invalidate = vi.spyOn(queryClient, "invalidateQueries").mockResolvedValue();
  const statuses: ConnectionStatus[] = [];
  const timers: { fn: () => void; ms: number }[] = [];
  const sockets: FakeSocket[] = [];
  const client = new EventsClient({
    queryClient,
    onStatus: (s) => statuses.push(s),
    onEvent: () => undefined,
    createSocket: (url) => {
      const s = new FakeSocket(url);
      sockets.push(s);
      return s as unknown as WebSocket;
    },
    setTimer: (fn, ms) => timers.push({ fn, ms }),
    clearTimer: () => undefined,
  });
  return { client, invalidate, statuses, timers, sockets };
}

class FakeSocket {
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((m: MessageEvent) => void) | null = null;
  readonly url: string;
  constructor(url: string) {
    this.url = url;
  }
  close() {
    this.onclose?.();
  }
}

describe("backoff", () => {
  it("doubles from 1 s and caps at 30 s", () => {
    let d = BACKOFF_START_MS;
    const seen = [d];
    for (let i = 0; i < 8; i++) seen.push((d = nextBackoff(d)));
    expect(seen.slice(0, 4)).toEqual([1000, 2000, 4000, 8000]);
    expect(Math.max(...seen)).toBe(BACKOFF_MAX_MS);
  });

  it("reconnects with since_seq after a drop and reports offline after repeated failures", () => {
    const { client, statuses, timers, sockets } = setup();
    client.start();
    sockets[0]?.onopen?.();
    const first = at(stream, 0);
    sockets[0]?.onmessage?.({ data: JSON.stringify(first) } as MessageEvent);
    for (let i = 0; i < OFFLINE_AFTER; i++) {
      sockets.at(-1)?.close();
      timers.at(-1)?.fn();
    }
    expect(timers.map((t) => t.ms)).toEqual([1000, 2000, 4000]);
    expect(sockets.at(-1)?.url).toBe(eventsUrl(first.seq));
    expect(statuses).toContain("offline");
    client.stop();
  });
});

describe("handling recorded events", () => {
  it("invalidates only what each event type can change, in sequence", () => {
    const { client, invalidate } = setup();
    for (const e of stream) client.handle(e);
    expect(client.seq).toBe(stream.at(-1)?.seq);
    expect(invalidate).not.toHaveBeenCalledWith();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: keys.labJobs() });
    const finished = stream.find((e) => e.type === "lab.job.finished");
    if (finished) expect(invalidationsFor(finished)).toEqual([keys.labJobs(), keys.experiments()]);
  });

  it("knows what every kind of event makes stale", () => {
    const studio = [keys.sessions(), keys.session("s1")];
    const expected: Record<string, readonly (readonly unknown[])[]> = {
      "round.started": [keys.experiments(), keys.rounds("run")],
      "client.validated": [],
      "verdict.issued": [],
      "stage1.completed": [keys.experiments(), keys.experiment("run"), keys.results()],
      "round.completed": [keys.experiments(), keys.experiment("run"), keys.results()],
      "lab.job.progress": [keys.labJobs()],
      "lab.job.finished": [keys.labJobs(), keys.experiments()],
      "chain.status.changed": [keys.chain(), keys.system()],
      "studio.session.started": [keys.sessions()],
      "studio.round.completed": [...studio, keys.experiments(), keys.attacks("run")],
      "studio.node.added": studio,
      "studio.node.changed": studio,
      "studio.node.removed": studio,
      "studio.session.finished": studio,
      resync: [[]],
    };
    for (const [type, stale] of Object.entries(expected)) {
      const event = {
        ...at(stream, 0),
        type: type as DeloraEvent["type"],
        experiment: "run",
        payload: { session_id: "s1" },
      };
      expect(invalidationsFor(event), type).toEqual(stale);
    }
  });

  it("refetches everything when a gap in seq shows events were missed", () => {
    const { client, invalidate } = setup();
    client.handle(at(stream, 0));
    invalidate.mockClear();
    client.handle(at(stream, 2)); // the event between them was missed
    expect(invalidate).toHaveBeenCalledWith();
  });

  it("refetches everything on the API's resync and continues from its latest_seq", () => {
    const { client, invalidate } = setup();
    client.handle(at(stream, 0));
    client.handle(resync);
    expect(invalidate).toHaveBeenCalledWith();
    expect(client.seq).toBe(resync.payload.latest_seq);
  });
});
