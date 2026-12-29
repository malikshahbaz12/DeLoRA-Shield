/**
 * I-34 in the console: the top bar's API and worker status (from /readyz) and the Admin System
 * page. Every answer is a recorded fixture (scripts/record-fixtures.ts --only-ops).
 */
import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { RUN } from "../test/run";
import { formatBytes, formatCount } from "../lib/format";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const system = body("admin-system") as Schemas["SystemStatus"];

describe("top bar status", () => {
  it("shows the API and an online worker", async () => {
    renderRoute("/" + RUN);
    const status = await screen.findByTestId("service-status");
    expect(status).toHaveAccessibleName("API ready, worker online");
    expect(status).toHaveTextContent("API");
    expect(status.title).toContain("Worker: ok (1 worker online)");
  });

  it("says when no worker is online (a 503 still carries the checks)", async () => {
    server.use(fixtureHandler("readyz-no-worker"));
    renderRoute("/" + RUN);
    const status = await screen.findByTestId("service-status");
    expect(status).toHaveTextContent("Worker offline");
    expect(status).toHaveAccessibleName("API ready, worker offline");
  });

  it("says when the API cannot be reached", async () => {
    server.use(http.get(`${apiBaseUrl()}/api/v1/readyz`, () => HttpResponse.error()));
    renderRoute("/" + RUN);
    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });

  it("says unreachable when a proxy answers in place of the API", async () => {
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/readyz`, () =>
        HttpResponse.html("<h1>Service unavailable</h1>", { status: 503 }),
      ),
    );
    renderRoute("/" + RUN);
    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });
});

describe("System page", () => {
  it("lists readiness, versions, workers and disk use from /admin/system", async () => {
    renderRoute("/admin/system" + RUN);
    expect(await screen.findByRole("heading", { level: 1, name: "System" })).toBeInTheDocument();
    expect(await screen.findByTestId("check-worker")).toHaveTextContent(
      system.readiness.checks.worker?.detail ?? "",
    );
    expect(screen.getByText(system.versions.api)).toBeInTheDocument();
    const workers = screen.getByRole("grid", { name: "Workers" });
    expect(within(workers).getAllByRole("row")).toHaveLength(system.workers.length + 1);
    expect(screen.getByTestId("runs-bytes")).toHaveTextContent(
      `${formatBytes(system.disk?.runs_bytes)} in ${formatCount(system.disk?.runs_files)} files`,
    );
    expect(screen.getByText("No errors logged since the API started.")).toBeInTheDocument();
  });
});
