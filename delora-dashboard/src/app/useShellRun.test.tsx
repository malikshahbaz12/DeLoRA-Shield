/**
 * P-2: on a Studio page the frame (run control, round keys, links to other pages) speaks of the
 * session on screen, not of whatever run the console looked at before.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "./router.test";

const session = body("studio-session") as Schemas["Session"];
const baseline = body("studio-session-baseline") as Schemas["Session"];
const scenario = body("studio-scenario") as Schemas["Scenario"];
const comparison = body("studio-comparison") as Schemas["Comparison"];

const runControl = () => screen.getByRole("combobox", { name: "Experiment" });
const roundControl = () => screen.getByRole("combobox", { name: "Round" });
const linkTo = (name: string) =>
  within(screen.getByRole("navigation", { name: "Main" }))
    .getByRole("link", { name })
    .getAttribute("href") ?? "";

describe("the frame on a Studio session", () => {
  it("names the session and its newest round, and puts no other run into the address", async () => {
    const { router } = renderRoute(`/studio/sessions/${session.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(session.name);
    });
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-005");
    });
    // The list of runs has arrived: this is when a default run used to be written.
    await screen.findByRole("heading", { level: 1, name: session.name });
    expect(router.state.location.search).toBe("");
  });

  it("leads to the other pages with the session's run and the round on screen", async () => {
    const { router } = renderRoute(`/studio/sessions/${session.id}?view=2`);
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-002");
    });
    expect(linkTo("Clients")).toBe(`/clients?exp=${String(session.experiment_id)}&round=round-002`);
    expect(router.state.location.search).toBe("?view=2");
  });

  it("[ and ] step through the session's rounds", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`/studio/sessions/${session.id}`);
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-005");
    });
    await user.keyboard("[["); // one "[" for user-event
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-004");
    });
    expect(router.state.location.search).toBe("?view=4");
    await user.keyboard("[["); // one "[" for user-event
    expect(router.state.location.search).toBe("?view=3");
    await user.keyboard("]]");
    // The newest round is the page's own state: it keeps following the session.
    await waitFor(() => {
      expect(router.state.location.search).toBe("");
    });
    expect(roundControl()).toHaveTextContent("round-005");
  });

  it("takes every step, also when they come faster than the page is drawn", async () => {
    const { router } = renderRoute(`/studio/sessions/${session.id}`);
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-005");
    });
    act(() => {
      for (let i = 0; i < 3; i += 1)
        document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "[", bubbles: true }));
    });
    expect(router.state.location.search).toBe("?view=2");
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-002");
    });
  });

  it("an address that still carries another run shows the session", async () => {
    renderRoute(`/studio/sessions/${session.id}${RUN}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(session.name);
    });
    expect(linkTo("Overview")).toBe(`/?exp=${String(session.experiment_id)}&round=round-005`);
  });
});

describe("the frame on Studio pages without a run", () => {
  it("names an arm that has no firewall, and links to no run", async () => {
    renderRoute(`/studio/sessions/${baseline.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(baseline.name);
    });
    expect(baseline.experiment_id).toBeNull();
    expect(linkTo("Clients")).toBe("/clients");
  });

  it("names the scenario or the comparison, which have no round", async () => {
    const first = renderRoute(`/studio/scenarios/${scenario.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(`${scenario.name}Scenario`);
    });
    expect(roundControl()).toBeDisabled();
    expect(first.router.state.location.search).toBe("");
    first.unmount();
    renderRoute(`/studio/comparisons/${comparison.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(`${comparison.name}Comparison`);
    });
    expect(roundControl()).toBeDisabled();
  });
});

describe("the frame on a run that people gave a name", () => {
  const live = body("live-run-open") as Schemas["LiveRunDetail"];
  const nothingYet = http.get(`${apiBaseUrl()}/api/v1/experiments/:exp/rounds`, () =>
    HttpResponse.json(null, { status: 404 }),
  );

  it("names a live run, also before the list of runs knows it", async () => {
    server.use(
      nothingYet,
      http.get(`${apiBaseUrl()}/api/v1/live/runs/${live.id}`, () => HttpResponse.json(live)),
    );
    renderRoute(`/settings?exp=live--${live.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(`${live.name}Live run`);
    });
  });

  it("names a Studio session, also before its first round", async () => {
    server.use(nothingYet);
    renderRoute(`/settings?exp=studio--${session.id}`);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent(`${session.name}Studio session`);
    });
  });
});

describe("the frame on every other page", () => {
  it("takes every press of the round buttons, up to the last round", async () => {
    const recorded = body("rounds") as Schemas["RoundList"];
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/experiments/:exp/rounds`, () =>
        HttpResponse.json({
          ...recorded,
          items: ["round-000", "round-001", "round-002"].map((round_id) => ({
            ...recorded.items[0],
            round_id,
          })),
        }),
      ),
    );
    const { router } = renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    const control = within(runControl().parentElement ?? document.body);
    const next = control.getByRole("button", { name: "Next round" });
    await waitFor(() => {
      expect(next).toBeEnabled();
    });
    act(() => {
      for (let i = 0; i < 5; i += 1) next.click();
    });
    expect(new URLSearchParams(router.state.location.search).get("round")).toBe("round-002");
    await waitFor(() => {
      expect(roundControl()).toHaveTextContent("round-002");
    });
  });

  it("says in words what the selected run is", async () => {
    renderRoute("/settings" + RUN);
    await waitFor(() => {
      expect(runControl()).toHaveTextContent("e2_detectionBackdoor 40%, α 0.5, seed 0");
    });
    expect(runControl()).toHaveAttribute(
      "title",
      "e2_detection: Backdoor, 40% attackers, α 0.5, seed 0\ne2_detection--backdoor-r0_4-a0_5-s0",
    );
  });
});
