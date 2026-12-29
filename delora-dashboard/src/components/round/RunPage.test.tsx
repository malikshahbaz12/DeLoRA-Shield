import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it, onTestFinished } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import { createQueryClient } from "../../app/queryClient";
import { body } from "../../test/fixtures";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";
import type { Lineage } from "../model/lineageText";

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

/** A round that the list of rounds knows without a result. Its verdicts are not even asked for:
 *  a request that no handler answers fails the test. */
function unjudged(l: Lineage) {
  const [listed] = (body("rounds-abandoned") as Schemas["RoundList"]).items;
  if (listed === undefined) throw new Error("no round was recorded");
  const run = `${V1}/experiments/${l.experiment_id}`;
  const now = { steps: l.steps };
  server.use(
    http.get(`${run}/rounds`, () =>
      HttpResponse.json({
        experiment_id: l.experiment_id,
        items: now.steps.map((s) => ({
          ...listed,
          round_id: s.round_id,
          result_available: s.judged,
        })),
      }),
    ),
    http.get(`${run}/rounds/:round/lineage`, ({ params }) =>
      HttpResponse.json({ ...l, steps: now.steps, round_id: String(params.round) }),
    ),
    http.get(`${run}/audit`, () => HttpResponse.json(body("audit-missing") as never, NOT_FOUND)),
  );
  return now;
}
const NOT_FOUND = { status: 404, headers: { "Content-Type": "application/problem+json" } };
const recorded = (name: string) => body(name) as Lineage;
const stopped = recorded("lineage-abandoned");
const training = { ...stopped, abandoned: false, under_way: true };
const live = recorded("lineage-under-way");
const unscreened = recorded("lineage-unscreened");
const at = (l: Lineage) => `?exp=${l.experiment_id}&round=${l.round_id}`;
const REASONS = [
  {
    name: "its nodes still train",
    lineage: training,
    round:
      "This round is under way. 9 of 20 nodes have trained. The firewall judges the updates when all of them are in.",
    run: "The firewall has not judged this run yet, so there is no audit log.",
    way: ["Watch its nodes", `/model${at(training)}`],
  },
  {
    name: "a live round is open",
    lineage: { ...live, steps: live.steps.slice(-1) },
    round:
      "This round is under way. 0 of 25 nodes have sent an update. The firewall judges the updates when the round is closed.",
    run: "The firewall has not judged this run yet, so there is no audit log.",
    way: ["Watch its nodes", `/live?live=${live.experiment_id.replace("live--", "")}`],
  },
  {
    name: "it was stopped",
    lineage: stopped,
    round: "This round ended before the firewall judged it. 9 of 20 nodes had trained.",
    run: "This run ended before the firewall judged it, so there is no audit log.",
    way: ["See its nodes", `/model${at(stopped)}`],
  },
  {
    name: "no firewall ran",
    lineage: unscreened,
    round: "No firewall judged this round: all 10 updates were merged, whatever they held.",
    run: "No firewall judged this run, so there is no audit log.",
    way: ["See how its model was made", `/model${at(unscreened)}`],
  },
] as const;

describe.each(REASONS)("a round without verdicts: $name", ({ lineage, round, run, way }) => {
  const [label, href] = way;

  it.each(["/", "/spectral", "/clients"])("%s says why, and where to go on", async (path) => {
    unjudged(lineage);
    renderRoute(path + at(lineage));
    expect(await screen.findByText(round)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", href);
    expect(screen.getByRole("list", { name: "Facts" })).toHaveTextContent("No verdicts");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText(/python -m/)).not.toBeInTheDocument();
  });

  it("/audit says that there is no log, without filters for it", async () => {
    unjudged(lineage);
    renderRoute(`/audit${at(lineage)}`);
    expect(await screen.findByText(run)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", href);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("searchbox", { name: "Client id" })).not.toBeInTheDocument();
  });
});

/** Every fault that the page shows from now on, also for a moment. */
function faults(): string[] {
  const seen: string[] = [];
  const watcher = new MutationObserver(() => {
    for (const alert of document.querySelectorAll('[role="alert"]')) seen.push(alert.textContent);
  });
  watcher.observe(document.body, { childList: true, subtree: true });
  onTestFinished(() => {
    watcher.disconnect();
  });
  return seen;
}

describe("a page that was open before its run was written", () => {
  const UNDER_WAY: Record<(typeof PAGES)[number], string | RegExp> = {
    "/": /^This round is under way\. 9 of 20 nodes have trained/,
    "/spectral": /^This round is under way\. 9 of 20 nodes have trained/,
    "/clients": /^This round is under way\. 9 of 20 nodes have trained/,
    "/model": "9 of 20 nodes have trained",
    "/attacks": "The firewall has not judged this run yet, so it has no verdicts to show.",
    "/audit": "The firewall has not judged this run yet, so there is no audit log.",
  };

  it.each(PAGES.flatMap((path) => ["", "&round=round-000"].map((round) => ({ path, round }))))(
    "$path moves on by itself, and shows no old error on the way ($round)",
    async ({ path, round }) => {
      const run = training.experiment_id;
      const session = {
        ...(body("studio-session") as Schemas["Session"]),
        id: run.replace("studio--", ""),
        name: "Eight laptops",
      };
      const [recorded] = list.items;
      if (recorded === undefined) throw new Error("no run was recorded");
      const fresh = { ...recorded, id: run, rounds_with_result: 0, last_run_utc: null };
      let written = false;
      const notYet = () => (written ? undefined : problem(404, "unknown-experiment"));
      unjudged(training);
      server.use(
        http.get(`${V1}/experiments/${run}/*`, notYet),
        http.get(`${V1}/runs/${run}/attacks`, notYet),
        // The list of rounds answers last.
        http.get(`${V1}/experiments/${run}/rounds`, async () => {
          await new Promise((done) => setTimeout(done, 60));
          return notYet();
        }),
        http.get(`${V1}/experiments`, () =>
          HttpResponse.json({ ...list, items: written ? [...list.items, fresh] : list.items }),
        ),
        http.get(`${V1}/studio/sessions/${session.id}`, () => HttpResponse.json(session)),
      );
      const seen = faults();
      const { client } = renderRoute(`${path}?exp=${run}${round}`);
      expect(
        await screen.findByText("“Eight laptops” has not run a round yet."),
      ).toBeInTheDocument();
      written = true;
      await client.refetchQueries({ queryKey: ["experiments"], exact: true });
      expect(await screen.findByText(UNDER_WAY[path])).toBeInTheDocument();
      expect(seen).toEqual([]);
    },
  );
});

describe("a round without verdicts", () => {
  it("that was stopped leads to the newest round of its run that was judged", async () => {
    const [step] = stopped.steps;
    if (step === undefined) throw new Error("no step was recorded");
    const judged = (round_id: string) => ({ ...step, round_id, judged: true });
    const last = { ...step, round_id: "round-002" };
    unjudged({ ...stopped, steps: [judged("round-000"), judged("round-001"), last] });
    server.use(
      http.get(`${V1}/experiments/${stopped.experiment_id}/rounds/round-001`, () =>
        HttpResponse.json(body("round") as never),
      ),
      http.get(`${V1}/experiments/${stopped.experiment_id}/rounds/round-001/clients`, () =>
        HttpResponse.json(body("clients") as never),
      ),
    );
    const { router } = renderRoute(`/clients?exp=${stopped.experiment_id}&round=round-002`);
    await userEvent.click(
      await screen.findByRole("button", { name: "Show its newest judged round" }),
    );
    expect(await screen.findByRole("grid", { name: "Clients" })).toBeInTheDocument();
    expect(router.state.location.search).toContain("round=round-001");
  });

  it("in which nobody trained leads to the newest run", async () => {
    unjudged({ ...stopped, nodes: [], expected: null });
    renderRoute(`/${at(stopped)}`);
    expect(
      await screen.findByText(
        "This round ended before the firewall judged it. No node had trained.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show the newest run" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "See its nodes" })).not.toBeInTheDocument();
  });

  it("shows its verdicts as soon as the list of rounds has them", async () => {
    const now = unjudged(training);
    const { client } = renderRoute(`/clients${at(training)}`);
    expect(await screen.findByText(/^This round is under way/)).toBeInTheDocument();
    now.steps = now.steps.map((s) => ({ ...s, judged: true }));
    const run = `${V1}/experiments/${training.experiment_id}/rounds/round-000`;
    server.use(
      http.get(run, () => HttpResponse.json(body("round") as never)),
      http.get(`${run}/clients`, () => HttpResponse.json(body("clients") as never)),
    );
    // What the console does by itself while it hears no events.
    await client.invalidateQueries({ predicate: (q) => q.state.data !== undefined });
    expect(await screen.findByRole("grid", { name: "Clients" })).toBeInTheDocument();
    expect(screen.queryByText(/^This round is under way/)).not.toBeInTheDocument();
  });

  it("shows the audit log as soon as the first round is judged", async () => {
    const now = unjudged(training);
    const { client } = renderRoute(`/audit${at(training)}`);
    expect(await screen.findByText(/^The firewall has not judged this run yet/)).toBeVisible();
    now.steps = now.steps.map((s) => ({ ...s, judged: true }));
    server.use(
      http.get(`${V1}/experiments/${training.experiment_id}/audit`, () =>
        HttpResponse.json(body("audit") as never),
      ),
    );
    await client.invalidateQueries({ predicate: (q) => q.state.data !== undefined });
    expect(await screen.findByRole("grid", { name: "Audit records" })).toBeInTheDocument();
  });

  it("asks once more for a log that is gone, not for ever", async () => {
    const [step] = stopped.steps;
    if (step === undefined) throw new Error("no step was recorded");
    unjudged({ ...stopped, abandoned: false, steps: [{ ...step, judged: true }] });
    let asked = 0;
    server.use(
      http.get(`${V1}/experiments/${stopped.experiment_id}/audit`, () => {
        asked += 1;
        return HttpResponse.json(body("audit-missing") as never, NOT_FOUND);
      }),
    );
    renderRoute(`/audit${at(stopped)}`);
    expect(await screen.findByText("This run has no audit log.")).toBeInTheDocument();
    await new Promise((done) => setTimeout(done, 300));
    expect(asked).toBeLessThanOrEqual(2);
  });

  it("keeps the keyboard's place among the rounds", async () => {
    const [step] = stopped.steps;
    if (step === undefined) throw new Error("no step was recorded");
    const steps = [
      { ...step, round_id: "round-000", judged: true },
      { ...step, round_id: "round-001" },
    ];
    unjudged({ ...stopped, experiment_id: RUN, steps });
    renderRoute(`/clients?exp=${RUN}&round=round-000`);
    await screen.findByRole("grid", { name: "Clients" });
    const column = () => screen.getByRole("button", { name: /^round-001: no verdicts/ });
    within(screen.getByRole("group", { name: "Rounds of this run" }))
      .getByRole("button", { name: /^round-000/ })
      .focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(await screen.findByText(/^This round ended before/)).toBeInTheDocument();
    expect(column()).toHaveFocus();
    expect(column()).toHaveAttribute("aria-pressed", "true");
  });
});
