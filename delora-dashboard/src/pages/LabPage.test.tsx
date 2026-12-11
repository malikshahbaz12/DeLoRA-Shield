import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { LAB_DEFAULTS, labFormSchema } from "../components/lab/labForm";
import { RUN } from "../app/router.test";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

type LabJob = Schemas["LabJob"];
const jobs = body("lab-jobs") as Schemas["LabJobList"];
const done = body("lab-job") as LabJob;
const created = body("lab-create") as LabJob;

describe("lab form schema", () => {
  it("accepts what the API accepted and rejects out-of-range values", () => {
    expect(labFormSchema.safeParse(fixture("lab-create").request.body).success).toBe(true);
    expect(labFormSchema.safeParse(LAB_DEFAULTS).success).toBe(true);
    expect(labFormSchema.safeParse({ ...LAB_DEFAULTS, n_clients: 21 }).success).toBe(false);
    expect(labFormSchema.safeParse({ ...LAB_DEFAULTS, attacker_ratio: 0.45 }).success).toBe(false);
    expect(labFormSchema.safeParse({ ...LAB_DEFAULTS, dirichlet_alpha: 0.3 }).success).toBe(false);
    expect(labFormSchema.safeParse({ ...LAB_DEFAULTS, rounds: 0 }).success).toBe(false);
  });
});

describe("Detection Lab page", () => {
  it("explains how to enable the lab when the API answers 403", async () => {
    server.use(fixtureHandler("lab-jobs-disabled"));
    renderRoute("/lab" + RUN);
    expect(await screen.findByText("The Detection Lab is disabled")).toBeInTheDocument();
    expect(screen.getByText("DELORA_LAB_ENABLED=1 make api")).toBeInTheDocument();
  });

  it("lists recorded jobs and shows the newest one", async () => {
    renderRoute("/lab" + RUN);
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
    }[recorded?.status ?? "failed"];
    expect(await screen.findByTestId("job-status")).toHaveTextContent(word);
  });

  it("shows a finished job's verdict summary and links to the run", async () => {
    renderRoute(`/lab${RUN}&job=${done.id}`);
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
    renderRoute(`/lab${RUN}&job=${done.id}`);
    const clients = await screen.findByRole("spinbutton", { name: "Clients" });
    await userEvent.clear(clients);
    await userEvent.type(clients, "30");
    expect(await screen.findByText("At most 20 clients")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled();
  });

  it("submits the form and follows the new job", async () => {
    server.use(fixtureHandler("lab-job-cancelled"));
    const { router } = renderRoute(`/lab${RUN}&job=${done.id}`);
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
    renderRoute(`/lab${RUN}&job=${done.id}`);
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
});
