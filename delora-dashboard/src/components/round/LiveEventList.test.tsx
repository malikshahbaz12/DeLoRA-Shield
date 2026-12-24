/** What the list of live events says in words; the figures themselves are read from the API. */
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DeloraEvent } from "../../api/events";
import { EventsProvider } from "../../app/EventsProvider";
import { body } from "../../test/fixtures";
import { testQueryClient } from "../../test/render";
import { open, say, stubWebSocket } from "../../test/socket";
import { LiveEventList } from "./LiveEventList";

const [recorded] = body("events-lab-job") as DeloraEvent[];

beforeEach(stubWebSocket);
afterEach(() => {
  vi.unstubAllGlobals();
});

function hears(type: DeloraEvent["type"], payload: Record<string, unknown>) {
  render(
    <QueryClientProvider client={testQueryClient()}>
      <EventsProvider>
        <LiveEventList />
      </EventsProvider>
    </QueryClientProvider>,
  );
  open();
  say({ ...recorded, type, experiment: "run", round: "round-002", payload } as DeloraEvent);
  return screen.getByRole("list", { name: "Live events" });
}

describe("what the bridge reports", () => {
  it("says how far a round is on the chain", () => {
    const list = hears("chain.round.updated", { phase: "reveal" });
    expect(list).toHaveTextContent("round-002 on the chain: reveal in run");
  });

  it("says how many clients were slashed", () => {
    expect(hears("chain.slash.executed", { attackers: 4 })).toHaveTextContent(
      "4 clients slashed in round-002",
    );
  });

  it("counts a single client as one", () => {
    expect(hears("chain.slash.executed", { attackers: 1 })).toHaveTextContent(
      "1 client slashed in round-002",
    );
  });
});
