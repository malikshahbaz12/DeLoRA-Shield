import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { ClientRow, Schemas } from "../api/client";
import { RUN } from "../test/run";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { filterClients } from "./ClientsPage";

const clients = (body("clients") as { items: ClientRow[] }).items;
const history = body("history") as Schemas["ClientHistory"];
const auditClient = body("audit-client") as Schemas["AuditPage"];
const quarantined = clients.filter((c) => c.verdict === "QUARANTINE");

function dataRows(grid: HTMLElement) {
  return within(grid).getAllByRole("row").slice(1);
}

describe("filterClients", () => {
  it("filters by verdict, stage and id substring", () => {
    expect(filterClients(clients, { verdict: "QUARANTINE", stage: null, q: "" })).toHaveLength(
      quarantined.length,
    );
    expect(filterClients(clients, { verdict: null, stage: "stage0", q: "" })).toEqual(
      clients.filter((c) => c.stage === "stage0"),
    );
    expect(
      filterClients(clients, { verdict: null, stage: null, q: "CLIENT-01" }).map(
        (c) => c.client_id,
      ),
    ).toEqual(clients.filter((c) => c.client_id.includes("client-01")).map((c) => c.client_id));
  });
});

describe("Clients page", () => {
  it("shows every client of the recorded round", async () => {
    renderRoute("/clients" + RUN);
    const grid = await screen.findByRole("grid", { name: "Clients" });
    await waitFor(() => {
      expect(dataRows(grid)).toHaveLength(clients.length);
    });
    expect(screen.getByText(/ of \d+ clients$/)).toHaveTextContent(
      `${String(clients.length)} of ${String(clients.length)} clients`,
    );
  });

  it("takes the verdict filter from the URL (as the Overview tiles link it)", async () => {
    renderRoute(`/clients${RUN}&verdict=QUARANTINE`);
    const grid = await screen.findByRole("grid", { name: "Clients" });
    await waitFor(() => {
      expect(dataRows(grid)).toHaveLength(quarantined.length);
    });
    expect(screen.getByText(/ of \d+ clients$/)).toHaveTextContent(
      `${String(quarantined.length)} of ${String(clients.length)} clients`,
    );
  });

  it("filters by id as you type and keeps the filter in the URL", async () => {
    const { router } = renderRoute("/clients" + RUN);
    const grid = await screen.findByRole("grid", { name: "Clients" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Client id" }), "client-01");
    const expected = clients.filter((c) => c.client_id.includes("client-01")).length;
    await waitFor(() => {
      expect(dataRows(grid)).toHaveLength(expected);
    });
    expect(router.state.location.search).toContain("q=client-01");
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(dataRows(grid)).toHaveLength(clients.length);
    });
  });

  it("drawer shows the client's history and audit records", async () => {
    renderRoute(`/clients${RUN}&client=${history.client_id}`);
    const dialog = await screen.findByRole("dialog");
    const historyTable = await within(dialog).findByRole("table", {
      name: `Verdict of ${history.client_id} in each round`,
    });
    expect(within(historyTable).getAllByRole("row").slice(1)).toHaveLength(history.items.length);
    await waitFor(() => {
      expect(
        within(dialog).getByText(
          `${auditClient.audit_log}:${String((auditClient.items[0]?.line ?? 0) + 1)}`,
        ),
      ).toBeInTheDocument();
    });
  });
});

describe("Suspected attack (FR-14)", () => {
  const target = quarantined[0]?.client_id ?? "";

  function withAttribution() {
    const list = body("clients") as Schemas["ClientList"];
    const items = list.items.map((c) =>
      c.client_id === target
        ? {
            ...c,
            attribution: {
              payload: "backdoor_like",
              coordination: "ring",
              ring_id: "ring-0942f2fe79d0",
              ring_size: 8,
              first_flagged_round: "round-000",
              confidence: 0.6,
              layers: [{ layer: "layer.5.attention.q_lin", share: 0.1635 }],
            },
          }
        : c,
    );
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round/clients", () =>
        HttpResponse.json({ ...list, items }),
      ),
    );
  }

  it("has no column when the round's policy ran no attribution", async () => {
    renderRoute("/clients" + RUN);
    const grid = await screen.findByRole("grid", { name: "Clients" });
    await waitFor(() => {
      expect(dataRows(grid)).toHaveLength(clients.length);
    });
    expect(within(grid).queryByText("Suspected attack")).not.toBeInTheDocument();
  });

  it("shows the hypothesis in the table and explains it in the drawer", async () => {
    withAttribution();
    renderRoute(`/clients${RUN}&client=${target}`);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Backdoor-like")).toBeInTheDocument();
    expect(within(dialog).getByText("ring of 8")).toBeInTheDocument();
    expect(within(dialog).getByText("layer.5.attention.q_lin")).toBeInTheDocument();
    expect(within(dialog).getByText(/not proof/)).toBeInTheDocument();
    const grid = screen.getByRole("grid", { name: "Clients", hidden: true });
    for (const h of ["Suspected attack", "Coordination", "Confidence", "First flagged"])
      expect(within(grid).getByText(h)).toBeInTheDocument();
    expect(within(grid).getAllByText("Backdoor-like")).toHaveLength(1);
  });

  it("shows the same hypothesis in the Spectral page's client detail", async () => {
    withAttribution();
    renderRoute(`/spectral${RUN}&client=${target}`);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Backdoor-like")).toBeInTheDocument();
  });
});
