import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import {
  LAB_DEFAULTS,
  alphaLabel,
  labFormSchema,
  labOptions,
  steps,
} from "../components/lab/labForm";
import { RUN } from "../test/run";
import { formatRate } from "../lib/format";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { apiBaseUrl } from "../api/client";
import { keys } from "../api/queries";
import { http, HttpResponse } from "msw/http";

type LabJob = Schemas["LabJob"];
const jobs = body("lab-jobs") as Schemas["LabJobList"];
const done = body("lab-job") as LabJob;
const created = body("lab-create") as LabJob;
const caps = body("capabilities") as Schemas["Capabilities"];
const interrupted = body("lab-job-interrupted") as LabJob;
const schema = labFormSchema(labOptions(caps));

describe("lab form schema (built from GET /api/v1/capabilities)", () => {
  const { limits } = caps.lab;

  it("accepts what the API accepted and rejects out-of-range values", () => {
    expect(schema.safeParse(fixture("lab-create").request.body).success).toBe(true);
    expect(schema.safeParse(interrupted.request).success).toBe(true);
    expect(schema.safeParse(LAB_DEFAULTS).success).toBe(true);
    const over = { ...LAB_DEFAULTS, n_clients: limits.n_clients.max + 1 };
    expect(schema.safeParse(over).success).toBe(false);
    const under = { ...LAB_DEFAULTS, rounds: limits.rounds.min - 1 };
    expect(schema.safeParse(under).success).toBe(false);
    const offStep = { ...LAB_DEFAULTS, attacker_ratio: 0.45 };
    expect(schema.safeParse(offStep).success).toBe(false);
    const unknownAlpha = { ...LAB_DEFAULTS, dirichlet_alpha: 0.3 };
    expect(schema.safeParse(unknownAlpha).success).toBe(false);
    expect(schema.safeParse({ ...LAB_DEFAULTS, attack: "adaptive" }).success).toBe(false);
  });

  it("offers exactly the API's choices", () => {
    const options = labOptions(caps);
    expect(options.modes).toEqual(caps.lab.modes);
    expect(options.attacks.map((a) => a.value)).toEqual(caps.lab.attacks);
    for (const a of options.attacks) {
      expect(a.label).toBe(caps.attacks.find((x) => x.id === a.value)?.label);
    }
    expect(options.alphas).toEqual(limits.dirichlet_alpha);
    const ratios = steps(limits.attacker_ratio);
    expect(ratios[0]).toBe(limits.attacker_ratio.min);
    expect(ratios.at(-1)).toBe(limits.attacker_ratio.max);
    expect(ratios).toEqual(options.ratios);
  });

  it("narrower limits from the API narrow the form", () => {
    const narrow = {
      ...caps,
      lab: { ...caps.lab, limits: { ...limits, n_clients: { min: 5, max: 8, step: null } } },
    };
    const s = labFormSchema(labOptions(narrow));
    expect(s.safeParse({ ...LAB_DEFAULTS, n_clients: 8 }).success).toBe(true);
    expect(s.safeParse({ ...LAB_DEFAULTS, n_clients: 9 }).success).toBe(false);
  });

  it("labels the most skewed and the near-IID alpha", () => {
    const alphas = limits.dirichlet_alpha;
    const lowest = Math.min(...alphas);
    expect(alphaLabel(lowest, alphas)).toMatch(/high skew/);
    expect(alphaLabel(1, [...alphas, 1])).toBe("1.0 (near IID)");
  });
});

// I-30: the Detection Lab is the Studio's Quick run tab; /lab redirects there. The I-21 tests run
// through both entry points.
describe.each([
  ["the /lab redirect", "/lab" + RUN],
  ["the Studio Quick run tab", "/studio" + RUN + "&mode=quick"],
])("Detection Lab page (%s)", (_entry, base) => {
  it("explains how to enable the lab when the API answers 403", async () => {
    server.use(fixtureHandler("lab-jobs-disabled"));
    renderRoute(base);
    expect(await screen.findByText("The Detection Lab is disabled")).toBeInTheDocument();
    expect(screen.getByText("DELORA_LAB_ENABLED=1 make api")).toBeInTheDocument();
  });

  it("lists recorded jobs and shows the newest one", async () => {
    renderRoute(base);
    const grid = await screen.findByRole("grid", { name: "Lab runs" });
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(jobs.items.length);
    });
    // The newest job is shown; its detail is one of the recorded job responses.
    const newest = jobs.items[0];
    const recorded = [done, body("lab-job-cancelled") as LabJob].find((j) => j.id === newest?.id);
    expect(recorded).toBeDefined();
    const word = {
      succeeded: "Finished",
      cancelled: "Cancelled",
      failed: "Failed",
      queued: "Queued",
      running: "Running",
      interrupted: "Interrupted",
    }[recorded?.status ?? "failed"];
    expect(await screen.findByTestId("job-status")).toHaveTextContent(word);
  });

  it("follows a running job: what it does, how far it is, the worker's latest line", async () => {
    const running: LabJob = { ...done, status: "running", step: "stage1", progress: 0.4 };
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/lab/jobs/${done.id}`, () => HttpResponse.json(running)),
    );
    renderRoute(`${base}&job=${done.id}`);
    expect(await screen.findByText("Comparing the updates (Stage 1)")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Run progress" })).toHaveAttribute(
      "aria-valuenow",
      "40",
    );
    const latest = screen.getByTestId("job-latest");
    expect(latest).toHaveTextContent(done.log_tail.at(-1) ?? "");
    expect(latest.nextElementSibling).toHaveTextContent(formatRate(running.progress));
  });

  it("can start the next run as soon as the running one has finished", async () => {
    let running: string | null = done.id;
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/lab/jobs`, () => HttpResponse.json({ ...jobs, running })),
    );
    const { client } = renderRoute(`${base}&job=${done.id}`);
    expect(await screen.findByText(/One lab run at a time/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled();
    running = null;
    await act(() => client.invalidateQueries({ queryKey: keys.labJobs() }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Start run" })).toBeEnabled();
    });
  });

  it("shows a finished job's verdict summary and links to the run", async () => {
    renderRoute(`${base}&job=${done.id}`);
    const summary = await screen.findByRole("list", { name: "Verdict summary" });
    for (const [verdict, n] of Object.entries(done.summary ?? {})) {
      if (n === 0) continue;
      expect(summary).toHaveTextContent(String(n));
      expect(verdict).toMatch(/ALLOW|QUARANTINE|BLOCK|REJECT/);
    }
    expect(screen.getByRole("link", { name: "Open in Overview" })).toHaveAttribute(
      "href",
      `/?exp=${done.experiment_id ?? ""}`,
    );
  });

  it("blocks invalid input before it reaches the API", async () => {
    renderRoute(`${base}&job=${done.id}`);
    const clients = await screen.findByRole("spinbutton", { name: "Clients" });
    await userEvent.clear(clients);
    await userEvent.type(clients, String(caps.lab.limits.n_clients.max + 10));
    const max = String(caps.lab.limits.n_clients.max);
    expect(await screen.findByText(`At most ${max} clients`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled();
  });

  it("submits the form and follows the new job", async () => {
    server.use(fixtureHandler("lab-job-cancelled"));
    const { router } = renderRoute(`${base}&job=${done.id}`);
    const start = await screen.findByRole("button", { name: "Start run" });
    await waitFor(() => {
      expect(start).toBeEnabled();
    });
    await userEvent.click(start);
    await waitFor(() => {
      expect(router.state.location.search).toContain(`job=${created.id}`);
    });
  });

  it("says another run is in progress on a 409", async () => {
    server.use(fixtureHandler("lab-create-conflict"));
    renderRoute(`${base}&job=${done.id}`);
    const start = await screen.findByRole("button", { name: "Start run" });
    await waitFor(() => {
      expect(start).toBeEnabled();
    });
    await userEvent.click(start);
    expect(await screen.findByText("A lab run is already in progress")).toBeInTheDocument();
    expect(
      screen.getByText((fixture("lab-create-conflict").body as { detail: string }).detail),
    ).toBeInTheDocument();
  });

  it("reads its limits and attacks from capabilities", async () => {
    renderRoute(`${base}&job=${done.id}`);
    const { n_clients: n, rounds } = caps.lab.limits;
    const clients = await screen.findByRole("spinbutton", { name: "Clients" });
    expect(clients).toHaveAttribute("min", String(n.min));
    expect(clients).toHaveAttribute("max", String(n.max));
    expect(screen.getByText(`${String(n.min)} to ${String(n.max)}`)).toBeInTheDocument();
    expect(screen.getByText(`${String(rounds.min)} to ${String(rounds.max)}`)).toBeInTheDocument();
    const backdoor = caps.attacks.find((a) => a.id === LAB_DEFAULTS.attack);
    expect(screen.getByRole("combobox", { name: "Attack" })).toHaveTextContent(
      backdoor?.label ?? "",
    );
  });

  it("names a run's mode and attack as the form does", async () => {
    renderRoute(`${base}&job=${done.id}`);
    const attack = caps.attacks.find((a) => a.id === done.request.attack)?.label ?? "";
    const facts = await screen.findByLabelText("Run parameters");
    await waitFor(() => {
      expect(facts).toHaveTextContent(`Attack${attack}`);
    });
    expect(facts).toHaveTextContent("ModeFast preview (synthetic)");
    const row = (await screen.findAllByRole("row")).find((r) => r.textContent.includes(done.id));
    expect(row).toHaveTextContent(attack);
  });

  it("says when no worker is running, with the command to start one", async () => {
    server.use(fixtureHandler("capabilities-no-worker"));
    renderRoute(`${base}&job=${done.id}`);
    expect(await screen.findByText("No worker is running")).toBeInTheDocument();
    expect(screen.getByText("make worker")).toBeInTheDocument();
  });

  it("no worker notice while the recorded worker is online", async () => {
    expect(caps.lab.worker_online).toBe(true);
    renderRoute(`${base}&job=${done.id}`);
    await screen.findByRole("spinbutton", { name: "Clients" });
    expect(screen.queryByText("No worker is running")).not.toBeInTheDocument();
  });

  it("an interrupted job explains itself and retries", async () => {
    const posted: string[] = [];
    const onStart = ({ request }: { request: Request }) => {
      if (request.method === "POST") posted.push(new URL(request.url).pathname);
    };
    server.events.on("request:start", onStart);
    renderRoute(`${base}&job=${interrupted.id}`);
    expect(await screen.findByTestId("job-status")).toHaveTextContent("Interrupted");
    expect(screen.getByText("The run was interrupted")).toBeInTheDocument();
    expect(screen.getByText(new RegExp(interrupted.error ?? "", "i"))).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(posted).toContain(`/api/v1/lab/jobs/${interrupted.id}/retry`);
    });
    server.events.removeListener("request:start", onStart);
  });

  it("shows the API's answer when a retry is refused", async () => {
    server.use(fixtureHandler("lab-retry-conflict"));
    renderRoute(`${base}&job=${interrupted.id}`);
    await userEvent.click(await screen.findByRole("button", { name: "Retry" }));
    const detail = (fixture("lab-retry-conflict").body as { detail: string }).detail;
    expect(await screen.findByText(detail)).toBeInTheDocument();
  });

  it("shows the attempt number of a retried job", async () => {
    const retried = body("lab-retry") as LabJob;
    expect(retried.attempt).toBe(2);
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/lab/jobs/${retried.id}`, () => HttpResponse.json(retried)),
    );
    renderRoute(`${base}&job=${retried.id}`);
    // The POST /retry answer is the re-queued job as GET /lab/jobs/{id} returns it.
    expect(await screen.findByLabelText("Run parameters")).toHaveTextContent("Attempt2");
  });
});
