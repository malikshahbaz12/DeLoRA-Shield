import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import { createQueryClient } from "../../app/queryClient";
import { body } from "../../test/fixtures";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";

const V1 = `${apiBaseUrl()}/api/v1`;
const list = body("experiments") as Schemas["ExperimentList"];
/** The run whose rounds were recorded. */
const RUN = (body("rounds") as Schemas["RoundList"]).experiment_id;
const problem = (status: number, slug: string, detail = "") =>
  HttpResponse.json(
    {
      type: `urn:delora-shield:problem:${slug}`,
      title: "Not Found",
      status,
      detail,
      instance: "/x",
      request_id: `request-${slug}`,
    },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
/** The API knows no such run, whatever is asked about it. */
const unknown = (run: string) =>
  http.get(`${V1}/experiments/${run}/*`, () => problem(404, "unknown-experiment"));
const gone = [
  unknown("gone"),
  http.get(`${V1}/runs/gone/attacks`, () => problem(404, "unknown-experiment")),
];
const PAGES = ["/", "/spectral", "/clients", "/model", "/attacks", "/audit"] as const;
const ONE_ROUND = ["/", "/spectral", "/clients", "/model"] as const;

describe("an address that names a run which is not there", () => {
  it.each(PAGES)("%s says so, once, and offers the newest run", async (path) => {
    server.use(...gone);
    const { router } = renderRoute(`${path}?exp=gone`);
    expect(await screen.findByText(/^No run is named “gone”\./)).toBeInTheDocument();
    expect(screen.queryByText("Reading the round")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);

    await userEvent.click(screen.getByRole("button", { name: "Show the newest run" }));
    await waitFor(() => {
      const now = new URLSearchParams(router.state.location.search).get("exp");
      expect(list.items.map((e) => e.id)).toContain(now);
    });
    expect(screen.queryByText(/^No run is named/)).not.toBeInTheDocument();
  });

  it.each(ONE_ROUND)("%s says that the run has no such round", async (path) => {
    server.use(
      http.get(`${V1}/experiments/${RUN}/rounds/round-900`, () => problem(404, "unknown-round")),
      http.get(`${V1}/experiments/${RUN}/rounds/round-900/*`, () => problem(404, "unknown-round")),
    );
    const { router } = renderRoute(`${path}?exp=${RUN}&round=round-900`);
    expect(await screen.findByText("This run has no round named “round-900”.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show its newest round" }));
    await waitFor(() => {
      expect(router.state.location.search).toContain("round=round-000");
    });
  });
});

it("an address that names nothing after ?exp= shows the newest run", async () => {
  server.use(
    http.get(`${V1}/experiments/:exp/rounds`, ({ params }) =>
      HttpResponse.json({ ...(body("rounds") as object), experiment_id: String(params.exp) }),
    ),
  );
  const { router } = renderRoute("/attacks?exp=&round=");
  await waitFor(() => {
    const now = new URLSearchParams(router.state.location.search);
    expect(list.items.map((e) => e.id)).toContain(now.get("exp"));
    expect(now.get("round")).toBe("round-000");
  });
});

describe("a run before its first round", () => {
  it("a Studio session is named, with the way to it", async () => {
    const session = body("studio-session") as Schemas["Session"];
    server.use(
      unknown(`studio--${session.id}`),
      http.get(`${V1}/studio/sessions/${session.id}`, () => HttpResponse.json(session)),
    );
    renderRoute(`/?exp=studio--${session.id}`);
    expect(
      await screen.findByText(`“${session.name}” has not run a round yet.`),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the session" })).toHaveAttribute(
      "href",
      `/studio/sessions/${session.id}`,
    );
  });

  it("a session that was deleted is an unknown run, at once", async () => {
    let asked = 0;
    server.use(
      unknown("studio--deleted"),
      http.get(`${V1}/studio/sessions/deleted`, () => {
        asked += 1;
        return problem(404, "session-not-found");
      }),
    );
    renderRoute("/?exp=studio--deleted", createQueryClient()); // with the console's own retry rule
    expect(await screen.findByText(/^No run is named “studio--deleted”/)).toBeInTheDocument();
    expect(asked).toBe(1);
  });

  it("a live run is named, with the way to it", async () => {
    const run = body("live-run-open") as Schemas["LiveRunDetail"];
    server.use(
      unknown(`live--${run.id}`),
      http.get(`${V1}/live/runs/${run.id}`, () => HttpResponse.json(run)),
    );
    renderRoute(`/clients?exp=live--${run.id}`);
    expect(await screen.findByText(`“${run.name}” has no judged round yet.`)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the live run" })).toHaveAttribute(
      "href",
      `/live?live=${run.id}`,
    );
  });

  it("appears by itself once the list names it", async () => {
    let written = false;
    const [recorded] = list.items;
    if (recorded === undefined) throw new Error("no run was recorded");
    const fresh = { ...recorded, id: "fresh" };
    server.use(
      http.get(`${V1}/experiments`, () =>
        HttpResponse.json({ ...list, items: written ? [...list.items, fresh] : list.items }),
      ),
      http.get(`${V1}/experiments/fresh/rounds`, () =>
        written
          ? HttpResponse.json({ ...(body("rounds") as object), experiment_id: "fresh" })
          : problem(404, "unknown-experiment"),
      ),
      http.get(`${V1}/runs/fresh/attacks`, () => problem(404, "unknown-experiment")),
    );
    const { client } = renderRoute("/attacks?exp=fresh");
    expect(await screen.findByText(/^No run is named “fresh”/)).toBeInTheDocument();
    written = true;
    await client.refetchQueries({ queryKey: ["experiments"], exact: true });
    await waitFor(() => {
      expect(screen.queryByText(/^No run is named/)).not.toBeInTheDocument();
    });
  });
});

describe("a failure", () => {
  it("of the list of runs is said once, and the run control does not say that it loads", async () => {
    let fail = true;
    server.use(
      http.get(`${V1}/experiments`, () =>
        fail ? problem(500, "internal", "internal error") : HttpResponse.json(list),
      ),
    );
    renderRoute("/");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("request-internal");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByRole("combobox", { name: "Experiment" })).toHaveTextContent(
      "Runs not loaded",
    );
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
  });

  it("one Retry asks again for everything that failed on the page", async () => {
    let fail = true;
    const asked: string[] = [];
    const failing = (path: string) =>
      http.get(`${V1}/experiments/${RUN}/rounds/round-000${path}`, () => {
        asked.push(path);
        return fail ? problem(500, "internal", "internal error") : undefined;
      });
    server.use(failing(""), failing("/clients"), failing("/projection"));
    renderRoute(`/spectral?exp=${RUN}&round=round-000`);
    await waitFor(() => {
      expect(new Set(asked)).toEqual(new Set(["", "/clients", "/projection"]));
    });
    const [first] = await screen.findAllByRole("button", { name: "Retry" });
    if (first === undefined) throw new Error("no Retry");
    fail = false;
    await userEvent.click(first);
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
  });
});
