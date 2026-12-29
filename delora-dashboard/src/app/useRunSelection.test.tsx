import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute, testQueryClient } from "../test/render";
import { runModeOf, UNLISTED_RETRY_MS, useRunSelection } from "./useRunSelection";

const list = body("experiments") as Schemas["ExperimentList"];
const recorded = list.items[0];
if (recorded === undefined) throw new Error("no run was recorded");
const fresh = { ...recorded, id: "lab--just-written", lab: true };
const other = list.items.find((e) => e.id !== recorded.id)?.id ?? "";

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

describe("the default run in the address", () => {
  it("does not overtake a redirect: an old Detection Lab link still opens Quick run", async () => {
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/experiments/:exp/rounds`, ({ params }) =>
        HttpResponse.json({ ...(body("rounds") as object), experiment_id: String(params.exp) }),
      ),
    );
    // The list of runs and the Studio's code are there already, as after a first visit.
    const { router } = renderRoute("/studio");
    const at = () => new URLSearchParams(router.state.location.search);
    await waitFor(() => {
      expect(at().get("exp")).not.toBeNull();
    });
    await act(async () => {
      await router.navigate("/lab?job=0123456789abcdef");
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/studio");
      expect(at().get("round")).not.toBeNull();
    });
    expect(at().get("job")).toBe("0123456789abcdef");
    expect(at().get("mode")).toBe("quick");
  });
});

describe("how the updates of a run were made", () => {
  it("is not known before the first round has a manifest", () => {
    expect(runModeOf(recorded)).toBe("Trained");
    expect(runModeOf({ ...recorded, last_run_utc: null })).toBeNull();
  });
});

describe("showing another run", () => {
  function Switcher() {
    const { open } = useRunSelection();
    return (
      <button
        type="button"
        onClick={() => {
          open(other);
        }}
      >
        Other run
      </button>
    );
  }

  it("keeps the filters, but not the client, the page and the line of the run before", async () => {
    const router = createMemoryRouter([{ path: "/audit", element: <Switcher /> }], {
      initialEntries: [
        `/audit?exp=${recorded.id}&round=round-000&verdict=QUARANTINE&client=client-04&cursor=50&line=60`,
      ],
    });
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/experiments/:exp/rounds`, ({ params }) =>
        HttpResponse.json({ ...(body("rounds") as object), experiment_id: params.exp }),
      ),
    );
    render(
      <QueryClientProvider client={testQueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Other run" }));
    await waitFor(() => {
      expect(new URLSearchParams(router.state.location.search).get("exp")).toBe(other);
    });
    const now = new URLSearchParams(router.state.location.search);
    expect(now.get("verdict")).toBe("QUARANTINE");
    for (const key of ["client", "cursor", "line"]) expect(now.has(key), key).toBe(false);
  });
});
