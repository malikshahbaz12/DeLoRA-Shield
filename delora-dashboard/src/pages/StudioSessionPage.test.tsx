/**
 * I-31 live run console, on a recorded session: 12 honest nodes; after round 3 an 8-node Sybil
 * ring was added and the firewall quarantined it in rounds 3-5. Tests: tiles move when a live
 * event lands, timeline scrubbing, and the scoreboard matrix equals the API's.
 */
import { RUN } from "../app/router.test";
import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import type { DeloraEvent } from "../api/events";
import { EventsProvider } from "../app/EventsProvider";
import { routeObjects } from "../app/router";
import { tilesAt } from "../components/studio/network";
import { TooltipProvider } from "../design/primitives/Tooltip";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute, testQueryClient } from "../test/render";

const session = body("studio-session") as Schemas["Session"];
const rounds = body("studio-rounds") as Schemas["SessionRoundList"];
const board = body("studio-scoreboard") as Schemas["Scoreboard"];
const URL = `/studio/sessions/${session.id}${RUN}`;
const ringIds = session.nodes
  .filter((n) => n.designated_role === "malicious")
  .map((n) => n.node_id);

const tile = (id: string) => {
  const el = document.querySelector(`[data-node="${id}"]`);
  if (!(el instanceof HTMLElement)) throw new Error(`no tile ${id}`);
  return el;
};

describe("network model", () => {
  it("groups the recorded final round by verdict; the late ring is quarantined", () => {
    const tiles = tilesAt(session, rounds.items, 5);
    expect(ringIds).toHaveLength(8);
    for (const id of ringIds) {
      const t = tiles.find((x) => x.nodeId === id);
      expect(t?.group).toBe("QUARANTINE");
      expect(t?.role).toBe("malicious");
      // not in rounds 0-2, quarantined in 3-5
      expect(t?.history.map((h) => h.verdict)).toEqual([
        null,
        null,
        null,
        "QUARANTINE",
        "QUARANTINE",
        "QUARANTINE",
      ]);
    }
  });

  it("before the ring joined, its nodes are in no round", () => {
    const tiles = tilesAt(session, rounds.items, 1);
    for (const id of ringIds) expect(tiles.find((x) => x.nodeId === id)?.group).toBe("absent");
  });
});

describe("live run console", () => {
  it("shows the counter, the role rings and the API's matrix", async () => {
    const user = userEvent.setup();
    renderRoute(URL);
    expect(await screen.findByTestId("round-counter")).toHaveTextContent(
      `Round ${String(session.current_round)} of ${String(session.rounds)}`,
    );
    expect(screen.getByTestId("session-status")).toHaveTextContent("Finished");
    expect(screen.getAllByText("Simulated").length).toBeGreaterThan(0);
    await waitFor(() => {
      expect(tile(ringIds[0] ?? "").dataset.group).toBe("QUARANTINE");
    });
    expect(tile(ringIds[0] ?? "").querySelector("svg")?.dataset.role).toBe("malicious");
    expect(screen.getByTestId("firewall-wall")).toBeInTheDocument();
    // Scoreboard tab (default): the matrix is the API's, cell by cell.
    const m = board.matrix;
    for (const k of [
      "malicious_excluded",
      "malicious_merged",
      "honest_excluded",
      "honest_merged",
    ] as const) {
      expect(await screen.findByTestId(k)).toHaveTextContent(String(m[k]));
    }
    expect(screen.getAllByText("Designated role (you assigned)").length).toBeGreaterThan(0);
    // Every control that would run a round is off once the session has finished.
    for (const name of ["Run round", "Run 5", "Run to end", "Pause", "Stop"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
    await user.click(tile(ringIds[0] ?? "").querySelector("button") as HTMLElement);
    expect(screen.getByTestId("node-detail")).toHaveTextContent(ringIds[0] ?? "");
  });

  it("links the chosen node to its evidence in Clients, for the round on view", async () => {
    const user = userEvent.setup();
    renderRoute(URL);
    const id = ringIds[0] ?? "";
    await waitFor(() => {
      expect(tile(id).dataset.group).toBe("QUARANTINE");
    });
    await user.click(tile(id).querySelector("button") as HTMLElement);
    const href = screen.getByRole("link", { name: "Evidence in Clients" }).getAttribute("href");
    const target = new window.URL(href ?? "", "http://console");
    const last = rounds.items.at(-1);
    // The firewall knows a node by the id it submitted under.
    const client = last?.nodes.find((n) => n.node_id === id)?.submitted_id;
    expect(target.pathname).toBe("/clients");
    expect(Object.fromEntries(target.searchParams)).toEqual({
      exp: session.experiment_id,
      round: last?.round_id,
      client,
    });
  });

  it("choosing a point of the projection chooses its node", async () => {
    const user = userEvent.setup();
    const last = rounds.items.at(-1);
    const nodes = last?.nodes ?? [];
    // The recorded projection of another run, its points named after this session's clients.
    const recorded = body("projection") as Schemas["Projection"];
    const points = recorded.points
      .slice(0, nodes.length)
      .map((p, i) => ({ ...p, client_id: nodes[i]?.submitted_id ?? "" }));
    server.use(
      http.get(
        `${apiBaseUrl()}/api/v1/experiments/${session.experiment_id ?? ""}/rounds/${last?.round_id ?? ""}/projection`,
        () => HttpResponse.json({ ...recorded, points }),
      ),
    );
    renderRoute(`${URL}&tab=spectral`);
    const scatter = await screen.findByTestId("scatter-2d");
    const third = nodes[2];
    await user.click(
      within(scatter).getByRole("button", { name: new RegExp(`^${third?.submitted_id ?? ""},`) }),
    );
    expect(screen.getByTestId("node-detail")).toHaveTextContent(third?.node_id ?? "");
  });

  it("scrubbing the timeline shows an earlier round", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`${URL}&tab=timeline`);
    const slider = await screen.findByRole("slider", { name: "Viewing round" });
    expect(screen.getByTestId("viewing-round")).toHaveTextContent("5");
    await user.click(screen.getByRole("button", { name: "View round 1" }));
    await waitFor(() => {
      expect(new URLSearchParams(router.state.location.search).get("view")).toBe("1");
    });
    expect(slider).toHaveValue("1");
    for (const id of ringIds) expect(tile(id).dataset.group).toBe("absent");
    await user.click(screen.getByRole("button", { name: "Back to latest" }));
    await waitFor(() => {
      expect(tile(ringIds[0] ?? "").dataset.group).toBe("QUARANTINE");
    });
  });

  it("a finished session refuses another round (recorded 409)", () => {
    const ended = fixture("studio-session-step-ended");
    expect(ended.status).toBe(409);
    expect((ended.body as { type: string }).type).toMatch(/session-ended/);
  });
});

/** A WebSocket the test drives: the console's events client connects to it. */
class FakeSocket {
  static last: FakeSocket | null = null;
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  readyState = 0;
  url: string;
  constructor(url: string) {
    this.url = url;
    FakeSocket.last = this;
    queueMicrotask(() => {
      this.readyState = 1;
      this.onopen?.();
    });
  }
  send() {
    /* the console never sends */
  }
  close() {
    this.readyState = 3;
  }
  emit(e: DeloraEvent) {
    this.onmessage?.({ data: JSON.stringify(e) });
  }
}

describe("tiles move on events", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("a studio.round.completed event refetches the session and moves the ring's tiles", async () => {
    vi.stubGlobal("WebSocket", FakeSocket);
    // The session as it was after round 1: 12 honest nodes, all merged.
    server.use(
      fixtureHandler("studio-session-r1"),
      fixtureHandler("studio-rounds-r1"),
      fixtureHandler("studio-scoreboard-r1"),
      fixtureHandler("studio-timeline-r1"),
    );
    const client = testQueryClient();
    const router = createMemoryRouter(routeObjects, { initialEntries: [URL] });
    render(
      <QueryClientProvider client={client}>
        <EventsProvider>
          <TooltipProvider>
            <RouterProvider router={router} />
          </TooltipProvider>
        </EventsProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId("round-counter")).toHaveTextContent("Round 1 of 6");
    const network = screen.getByTestId("network-view");
    expect(
      within(network).queryByRole("button", { name: new RegExp(`^${ringIds[0] ?? ""},`) }),
    ).toBeNull();
    await waitFor(() => {
      expect(FakeSocket.last?.readyState).toBe(1);
    });

    // The API moves on (recorded final answers), and the recorded event arrives.
    server.resetHandlers();
    const event = (fixture("events-studio").body as DeloraEvent[]).find(
      (e) => e.type === "studio.round.completed",
    );
    expect(event).toBeDefined();
    if (!event) return;
    act(() => {
      FakeSocket.last?.emit({ ...event, seq: 1 });
    });
    await waitFor(() => {
      expect(screen.getByTestId("round-counter")).toHaveTextContent("Round 6 of 6");
    });
    await waitFor(() => {
      expect(tile(ringIds[0] ?? "").dataset.group).toBe("QUARANTINE");
    });
    expect(tile("node-01").dataset.group).toBe("ALLOW");
    expect(tile("node-01").querySelectorAll("[data-testid=history] > span")).toHaveLength(6);
  });
});
