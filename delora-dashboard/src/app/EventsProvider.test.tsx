import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DeloraEvent } from "../api/events";
import { pollEvery, setLivePaused } from "../api/pause";
import { body } from "../test/fixtures";
import { drop, FakeWebSocket, open, say, stubWebSocket } from "../test/socket";
import { EventsProvider, REFRESH_MS, useEventListener, useLiveEvents } from "./EventsProvider";

const stream = body("events-lab-job") as DeloraEvent[];

let live: ReturnType<typeof useLiveEvents>;
const heard: DeloraEvent[] = [];
function Probe() {
  const now = useLiveEvents();
  useEffect(() => {
    live = now;
  });
  useEventListener((e) => heard.push(e));
  return null;
}

function mount() {
  const client = new QueryClient();
  // One query with an answer on the page, one that failed.
  client.setQueryData(["answered"], 1);
  const invalidate = vi.spyOn(client, "invalidateQueries").mockResolvedValue();
  const view = render(
    <QueryClientProvider client={client}>
      <EventsProvider>
        <Probe />
      </EventsProvider>
    </QueryClientProvider>,
  );
  return { client, invalidate, ...view };
}

const wait = (ms: number) => {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
};
function show(state: DocumentVisibilityState) {
  vi.spyOn(document, "visibilityState", "get").mockReturnValue(state);
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  stubWebSocket();
  heard.length = 0;
});
afterEach(() => {
  setLivePaused(false);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("asking again on a timer", () => {
  it("asks rarely while events arrive, every few seconds without them", () => {
    const { invalidate } = mount();
    open();
    expect(live.status).toBe("live");
    wait(REFRESH_MS.live - 1);
    expect(invalidate).not.toHaveBeenCalled();
    wait(1);
    expect(invalidate).toHaveBeenCalledTimes(1);

    drop();
    expect(live.status).toBe("reconnecting");
    invalidate.mockClear();
    wait(REFRESH_MS.withoutEvents);
    expect(invalidate).toHaveBeenCalled();
  });

  it("connects again as soon as any request is answered", async () => {
    const { client } = mount();
    open();
    drop();
    const tries = FakeWebSocket.all.length;
    await act(() => client.query({ queryKey: ["system"], queryFn: () => 1 }));
    expect(FakeWebSocket.all).toHaveLength(tries + 1);
    open();
    expect(live.status).toBe("live");
  });

  it("leaves a panel that shows an error alone, so it does not blink", () => {
    const { client, invalidate } = mount();
    open();
    wait(REFRESH_MS.live);
    const predicate = invalidate.mock.calls[0]?.[0]?.predicate;
    const answered = client.getQueryCache().find({ queryKey: ["answered"] });
    const failed = client.getQueryCache().build(client, {
      queryKey: ["failed"] as readonly unknown[],
    });
    expect(answered && predicate?.(answered)).toBe(true);
    expect(predicate?.(failed)).toBe(false);
  });

  it("does not ask from a hidden tab, and catches up when it is shown", () => {
    const { invalidate } = mount();
    open();
    show("hidden");
    wait(REFRESH_MS.live * 3);
    expect(invalidate).not.toHaveBeenCalled();
    show("visible");
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("stops with the page", () => {
    const { invalidate, unmount } = mount();
    open();
    unmount();
    wait(REFRESH_MS.live * 2);
    expect(invalidate).not.toHaveBeenCalled();
  });
});

describe("pausing", () => {
  it("stands still, says how much arrived, and catches up once on continue", () => {
    const { invalidate } = mount();
    open();
    say(stream[0]);
    invalidate.mockClear();
    expect(live).toMatchObject({ paused: false, waiting: 0 });

    act(() => {
      live.setPaused(true);
    });
    expect(pollEvery(5000)()).toBe(false);
    say(stream[1]);
    say(stream[2]);
    wait(REFRESH_MS.live * 2);
    expect(live).toMatchObject({ paused: true, waiting: 2 });
    expect(live.events).toHaveLength(3); // the event list itself stays complete
    expect(invalidate).not.toHaveBeenCalled();

    act(() => {
      live.setPaused(false);
    });
    expect(live).toMatchObject({ paused: false, waiting: 0 });
    expect(pollEvery(5000)()).toBe(5000);
    expect(invalidate).toHaveBeenCalledExactlyOnceWith();
    wait(REFRESH_MS.live);
    expect(invalidate).toHaveBeenCalledTimes(2);
  });
});

describe("sharing events", () => {
  it("keeps the newest first and tells every listener once", () => {
    mount();
    open();
    say(stream[0]);
    say(stream[1]);
    expect(live.events.map((e) => e.seq)).toEqual([stream[1]?.seq, stream[0]?.seq]);
    expect(heard.map((e) => e.seq)).toEqual([stream[0]?.seq, stream[1]?.seq]);
  });

  it("reports offline outside the provider instead of failing", () => {
    render(<Probe />);
    expect(live.status).toBe("offline");
    live.setPaused(true);
    expect(live.paused).toBe(false);
  });
});
