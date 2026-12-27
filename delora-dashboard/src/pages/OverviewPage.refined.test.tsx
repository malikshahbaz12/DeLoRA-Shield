import { act, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const small = body("round-small") as Schemas["RoundDetail"];
const smallClients = body("clients-small") as Schemas["ClientList"];
const TITLE = "This round was only format-checked.";

/** The pinned run answers with the recorded round of three nodes. */
function smallRound(policyVersion = small.result.policy_version) {
  const result = { ...small.result, policy_version: policyVersion };
  server.use(
    http.get("*/api/v1/experiments/:exp/rounds/:round/clients", () =>
      HttpResponse.json(smallClients as never),
    ),
    http.get("*/api/v1/experiments/:exp/rounds/:round", () =>
      HttpResponse.json({ ...small, result } as never),
    ),
  );
}

describe("a round with too few updates for Stage 1 (N-9)", () => {
  it.each(["/", "/clients", "/spectral"])("is announced on %s", async (path) => {
    smallRound();
    renderRoute(path + RUN);
    const note = (await screen.findByText(TITLE)).closest("[role]");
    expect(note).toHaveTextContent("3 updates are too few");
    expect(note).toHaveTextContent("Every update that passed Stage 0 was allowed");
  });

  it("asks for no policy as a Viewer, who may not read policies", async () => {
    smallRound("0.3.0");
    let asked = false;
    server.use(
      fixtureHandler("auth-me-viewer"),
      http.get("*/api/v1/policies/:version", () => {
        asked = true;
        return new HttpResponse(null, { status: 403 });
      }),
    );
    renderRoute("/" + RUN);
    const note = (await screen.findByText(TITLE)).closest("[role]");
    expect(note).toHaveTextContent("3 updates are too few");
    await screen.findByRole("button", { name: /viewer-1/ });
    expect(asked).toBe(false);
  });

  it("names the number the policy asks for when the policy is on file", async () => {
    smallRound("0.3.0");
    const policy = body("policy-0.3.0") as Schemas["PolicyDetail"];
    const least = (policy.content.stage1 as { min_clients: number }).min_clients;
    renderRoute("/" + RUN);
    const note = (await screen.findByText(TITLE)).closest("[role]");
    await waitFor(() => {
      expect(note).toHaveTextContent(`needs at least ${String(least)}`);
    });
    expect(note).toHaveTextContent("3 passed Stage 0");
  });

  it.each([
    ["/", ["scores", "spectrum"]],
    ["/spectral", ["scores", "spectrum", "projection"]],
  ])("leaves no empty chart and no error on %s", async (path, figures) => {
    smallRound();
    renderRoute(path + RUN);
    for (const what of figures) {
      expect(
        await screen.findByText(`No ${what}: Stage 1 did not run in this round.`),
      ).toBeInTheDocument();
    }
    expect(screen.queryByText(/Request id/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("scree-chart")).not.toBeInTheDocument();
  });

  it.each(["/", "/clients", "/clients?client=node-01"])(
    "claims no clear spectral check for a client on %s",
    async (path) => {
      smallRound();
      renderRoute(path.includes("?") ? `${path}&${RUN.slice(1)}` : path + RUN);
      const flags = await screen.findAllByTitle("Spectral: Stage 1 did not judge this update");
      expect(flags.length).toBeGreaterThanOrEqual(smallClients.items.length);
      expect(screen.queryByTitle("Spectral: clear")).not.toBeInTheDocument();
    },
  );

  it("is not said of a round that Stage 1 judged", async () => {
    renderRoute("/" + RUN);
    const grid = await screen.findByRole("grid", { name: "Highest-risk clients" });
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").length).toBeGreaterThan(1);
    });
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument();
  });
});

describe("the phase track", () => {
  it("says of a run that nobody attached that it is not on the chain", async () => {
    const rounds = body("chain-rounds") as Schemas["ChainRoundPage"];
    let asked: string | null = null;
    server.use(
      fixtureHandler("chain-status-ledger"),
      http.get("*/api/v1/chain/rounds", ({ request }) => {
        asked = new URL(request.url).searchParams.get("run_id");
        return HttpResponse.json({ ...rounds, items: [], total: 0, settled: 0, runs: [] } as never);
      }),
    );
    renderRoute("/" + RUN);
    const track = await screen.findByRole("list", { name: "Round phases" });
    await waitFor(() => {
      for (const phase of ["Commit", "Reveal", "Settle"])
        expect(within(track).getByText(phase).parentElement).toHaveAccessibleName(
          `${phase}: This run is not attached to the bridge, so its rounds are not settled`,
        );
    });
    // it asks for the run on screen only, not for the whole ledger
    expect(asked).toBe("e2_detection--backdoor-r0_4-a0_5-s0");
  });

  it("says of an attached run that its round waits, and of an older round that it is left out", async () => {
    const rounds = body("chain-rounds") as Schemas["ChainRoundPage"];
    const run = "e2_detection--backdoor-r0_4-a0_5-s0";
    let first: string | null = null;
    server.use(
      fixtureHandler("chain-status-ledger"),
      http.get("*/api/v1/chain/rounds", () =>
        HttpResponse.json({
          ...rounds,
          items: [],
          total: 0,
          settled: 0,
          runs: [{ run_id: run, attached_by: "cli", first_round: first, problem: null }],
        } as never),
      ),
    );
    const phases = async () => {
      const track = await screen.findByRole("list", { name: "Round phases" });
      return ["Commit", "Reveal", "Settle"].map((p) => within(track).getByText(p).parentElement);
    };
    const page = renderRoute("/" + RUN);
    await waitFor(async () => {
      for (const phase of await phases()) expect(phase).toHaveTextContent(/waits$/);
    });
    const [commit] = await phases();
    act(() => {
      commit?.focus();
    });
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "This round waits for the bridge, which settles the oldest rounds first",
    );
    page.unmount();
    first = "round-007";
    renderRoute("/" + RUN);
    await waitFor(async () => {
      for (const phase of await phases())
        expect(phase).toHaveAccessibleName(
          /: The bridge settles this run from round-007 on, so this round is left out$/,
        );
    });
  });

  it("says what is true of the chain phases: not deployed", async () => {
    renderRoute("/" + RUN);
    const track = await screen.findByRole("list", { name: "Round phases" });
    for (const phase of ["Commit", "Reveal", "Settle"]) {
      expect(within(track).getByText(phase).parentElement).toHaveAccessibleName(/not deployed/i);
    }
  });
});
