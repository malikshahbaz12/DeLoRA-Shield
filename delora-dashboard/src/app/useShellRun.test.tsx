/**
 * P-2: on a Studio page the frame (run control, round keys, links to other pages) speaks of the
 * session on screen, not of whatever run the console looked at before.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { body } from "../test/fixtures";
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

describe("the frame on every other page", () => {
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
