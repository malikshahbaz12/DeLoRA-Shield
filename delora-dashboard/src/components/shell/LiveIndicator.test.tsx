import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { OFFLINE_AFTER, type DeloraEvent } from "../../api/events";
import { setLivePaused } from "../../api/pause";
import { EventsProvider } from "../../app/EventsProvider";
import { TooltipProvider } from "../../design/primitives/Tooltip";
import { formatClock } from "../../lib/format";
import { body } from "../../test/fixtures";
import { testQueryClient } from "../../test/render";
import { drop, open, say, stubWebSocket } from "../../test/socket";
import { LiveIndicator } from "./LiveIndicator";

const stream = body("events-lab-job") as DeloraEvent[];

function mount() {
  const client = testQueryClient();
  render(
    <QueryClientProvider client={client}>
      <EventsProvider>
        <TooltipProvider>
          <LiveIndicator />
        </TooltipProvider>
      </EventsProvider>
    </QueryClientProvider>,
  );
  return client;
}
const state = (name: string) => screen.getByRole("status", { name: `Live events: ${name}` });

beforeEach(stubWebSocket);
afterEach(() => {
  setLivePaused(false);
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("LiveIndicator", () => {
  it("says in a word whether the page is current, never by colour alone", () => {
    mount();
    expect(state("Connecting")).toHaveTextContent("Connecting");
    open();
    expect(state("Live")).toHaveTextContent("Live");
    drop();
    expect(state("Reconnecting")).toHaveTextContent("Reconnecting");
    expect(state("Reconnecting")).toHaveAttribute("title", expect.stringContaining("asks the API"));
  });

  it("says Offline once several tries have failed", () => {
    vi.useFakeTimers();
    mount();
    for (let i = 0; i < OFFLINE_AFTER; i++) {
      drop();
      act(() => {
        vi.advanceTimersByTime(30_000);
      });
    }
    expect(state("Offline")).toHaveTextContent("Offline");
  });

  it("gives the time of the API's last answer", () => {
    const client = mount();
    open();
    expect(state("Live").textContent).toBe("Live"); // nothing has answered yet
    const at = new Date(2026, 11, 22, 21, 5, 9).getTime();
    act(() => {
      client.setQueryData(["round"], {}, { updatedAt: at });
    });
    expect(state("Live")).toHaveTextContent(formatClock(at));
  });

  it("pauses and continues from one button, and counts what arrived meanwhile", async () => {
    const user = userEvent.setup();
    mount();
    open();
    await user.click(screen.getByRole("button", { name: "Pause live updates" }));
    expect(state("Paused")).toBeInTheDocument();
    say(stream[0]);
    say(stream[1]);
    expect(state("Paused")).toHaveAttribute("title", expect.stringContaining("2 events"));
    await user.click(screen.getByRole("button", { name: "Continue live updates" }));
    expect(state("Live")).toBeInTheDocument();
  });
});
