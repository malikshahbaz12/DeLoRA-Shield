import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ClientRow, Schemas } from "../api/client";
import { RUN } from "../app/router.test";
import { body } from "../test/fixtures";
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
        within(dialog).getByText(`${auditClient.audit_log}:${String(auditClient.items[0]?.line)}`),
      ).toBeInTheDocument();
    });
  });
});
