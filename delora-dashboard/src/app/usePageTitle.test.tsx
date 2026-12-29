/** Every page has its own name: in the browser's tab and history, and for a screen reader. */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const session = body("studio-session") as Schemas["Session"];
const comparison = body("studio-comparison") as Schemas["Comparison"];
const scenario = body("studio-scenario") as Schemas["Scenario"];

beforeEach(() => {
  document.title = "DeLoRA-Shield"; // as in index.html
});

const titled = (name: string) =>
  waitFor(() => {
    expect(document.title).toBe(`${name} | DeLoRA-Shield`);
  });

describe("the name of a page", () => {
  it.each([
    [`/studio/sessions/${session.id}`, `Session ${session.name}`],
    [`/studio/scenarios/${scenario.id}`, `Scenario ${scenario.name}`],
    [`/studio/comparisons/${comparison.id}`, `Comparison: ${comparison.name}`],
    ["/lab" + RUN, "Studio"],
    ["/no-such-page", "Page not found"],
  ])("%s", async (path, name) => {
    renderRoute(path);
    await titled(name);
  });

  it("the sign-in page", async () => {
    server.use(fixtureHandler("auth-me-signed-out"));
    renderRoute("/clients" + RUN);
    await titled("Sign in");
  });

  it("is said once to a screen reader when another page opens, not on the first", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/" + RUN);
    await titled("Overview");
    const said = screen.getByTestId("page-announcer");
    expect(said).toHaveAttribute("aria-live", "polite");
    expect(said).toBeEmptyDOMElement();
    await user.click(screen.getByRole("link", { name: "Clients" }));
    await waitFor(() => {
      expect(said).toHaveTextContent(/^Clients$/);
    });
    // another view of the same page is not another page
    await router.navigate("/clients" + RUN + "&client=client-01");
    await new Promise((done) => setTimeout(done, 600));
    expect(said).toHaveTextContent(/^Clients$/);
    await router.navigate("/" + RUN);
    await waitFor(() => {
      expect(said).toHaveTextContent(/^Overview$/);
    });
  });
});
