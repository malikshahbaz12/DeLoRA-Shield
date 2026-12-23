import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { testQueryClient } from "../test/render";
import { UNLISTED_RETRY_MS, useRunSelection } from "./useRunSelection";

const list = body("experiments") as Schemas["ExperimentList"];
const recorded = list.items[0];
if (recorded === undefined) throw new Error("no run was recorded");
const fresh = { ...recorded, id: "lab--just-written", lab: true };

function Selected() {
  const { exp, experiment } = useRunSelection();
  return <p>{experiment ? `listed: ${experiment.id}` : `not listed yet: ${exp ?? "none"}`}</p>;
}

describe("a link to a run that has just been written", () => {
  /** The hook's own timer, turned by the test; every other timer runs as usual. */
  let turn: (() => void) | null = null;
  beforeEach(() => {
    const [set, clear] = [window.setInterval.bind(window), window.clearInterval.bind(window)];
    const OWN = -1;
    vi.spyOn(window, "setInterval").mockImplementation(((fn: () => void, ms?: number) => {
      if (ms !== UNLISTED_RETRY_MS) return set(fn, ms);
      turn = fn;
      return OWN;
    }) as typeof window.setInterval);
    vi.spyOn(window, "clearInterval").mockImplementation((id) => {
      if (id === OWN) turn = null;
      else clear(id);
    });
  });
  afterEach(() => {
    vi.restoreAllMocks();
    turn = null;
  });

  it("asks for the run list until it names the run, and lets a slow answer arrive", async () => {
    let asked = 0;
    let interrupted = 0;
    let answer: () => void = () => undefined;
    const slow = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/experiments/${fresh.id}/rounds`, () =>
        HttpResponse.json({ ...(body("rounds") as object), experiment_id: fresh.id }),
      ),
      http.get(`${apiBaseUrl()}/api/v1/experiments`, async ({ request }) => {
        asked += 1;
        request.signal.addEventListener("abort", () => {
          interrupted += 1;
        });
        if (asked === 1) return HttpResponse.json(list);
        await slow;
        return HttpResponse.json({ items: [...list.items, fresh] });
      }),
    );
    const router = createMemoryRouter([{ path: "/", element: <Selected /> }], {
      initialEntries: [`/?exp=${fresh.id}&round=round-000`],
    });
    render(
      <QueryClientProvider client={testQueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(turn).not.toBeNull(); // the list has arrived, without the run
    });
    expect(screen.getByText(`not listed yet: ${fresh.id}`)).toBeInTheDocument();

    act(() => turn?.());
    await waitFor(() => {
      expect(asked).toBe(2);
    });
    // Four more turns while the API is still working on the answer.
    for (let i = 0; i < 4; i++) act(() => turn?.());
    answer();
    expect(await screen.findByText(`listed: ${fresh.id}`)).toBeInTheDocument();
    expect(asked).toBe(2);
    expect(interrupted).toBe(0);
    expect(turn).toBeNull(); // and it stops asking
  });
});
