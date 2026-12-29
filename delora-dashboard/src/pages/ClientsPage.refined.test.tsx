import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ClientRow, Schemas } from "../api/client";
import { formatScore } from "../lib/format";
import { reasonCode, reasonLabel } from "../lib/reasons";
import { VERDICTS, type Verdict } from "../lib/verdicts";
import { catchDownloads, parseCsv } from "../test/csv";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";
import { filterClients } from "./ClientsPage";

const clients = (body("clients") as { items: ClientRow[] }).items;
const auditClient = body("audit-client") as Schemas["AuditPage"];
const rounds = body("history-rounds") as Schemas["ClientHistory"];
const NONE = { verdict: null, stage: null, q: "" };
const PEER = "S1:SKEW_PROJECTED_PEER";

async function rows(n: number) {
  const grid = await screen.findByRole("grid", { name: "Clients" });
  await waitFor(() => {
    expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(n);
  });
  return within(grid).getAllByRole("row").slice(1);
}

describe("filters by reason and flag", () => {
  const withReason = clients.filter((c) => c.reasons.some((r) => reasonCode(r) === PEER));
  const flagged = clients.filter((c) => c.spectral_flag === true);

  it("picks the clients that carry the reason or the flag", () => {
    expect(withReason.length).toBeGreaterThan(0);
    expect(filterClients(clients, { ...NONE, reason: PEER })).toEqual(withReason);
    expect(filterClients(clients, { ...NONE, flag: "spectral" })).toEqual(flagged);
    expect(filterClients(clients, { ...NONE, flag: "temporal" })).toEqual([]);
    expect(filterClients(clients, { ...NONE, flag: "none" })).toEqual(
      clients.filter((c) => c.spectral_flag !== true && c.temporal_flag !== true),
    );
  });

  it("restores a shared link, and clears every filter at once", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`/clients${RUN}&reason=${PEER}&flag=spectral`);
    await rows(withReason.length);
    expect(screen.getByRole("combobox", { name: "Reason" })).toHaveTextContent(reasonLabel(PEER));
    expect(screen.getByRole("combobox", { name: "Flag" })).toHaveTextContent("Spectral flag");
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await rows(clients.length);
    expect(router.state.location.search).not.toMatch(/reason=|flag=/);
  });

  it("offers the reasons that were given in this round, and no diagnostic", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/clients" + RUN);
    await rows(clients.length);
    await user.click(screen.getByRole("combobox", { name: "Reason" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Any reason",
      expect.stringContaining(reasonLabel(PEER)),
    ]);
    await user.click(screen.getByRole("option", { name: new RegExp(reasonLabel(PEER)) }));
    expect(new URLSearchParams(router.state.location.search).get("reason")).toBe(PEER);
    await rows(withReason.length);
  });
});

describe("the table", () => {
  it("names the stage that decided instead of its key", async () => {
    renderRoute("/clients" + RUN);
    const [first] = await rows(clients.length);
    expect(first).toHaveTextContent("Stage 1");
    expect(first).not.toHaveTextContent("stage1");
  });

  it("says what the line in every ruler is", async () => {
    renderRoute("/clients" + RUN);
    await rows(clients.length);
    expect(await screen.findByText(/threshold 0\.285/)).toBeInTheDocument();
  });
});

describe("Export CSV", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("writes the rows and the columns on screen, in their order", async () => {
    const user = userEvent.setup();
    const files = catchDownloads();
    renderRoute(`/clients${RUN}&verdict=QUARANTINE`);
    const expected = clients.filter((c) => c.verdict === "QUARANTINE");
    await rows(expected.length);
    // highest score first, and no Policy column
    const grid = screen.getByRole("grid", { name: "Clients" });
    await user.click(within(grid).getByRole("button", { name: "Projected peer" }));
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Policy" }));
    const shown = await rows(expected.length);

    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(files.map((f) => f.name)).toEqual([
      "clients-e2_detection--backdoor-r0_4-a0_5-s0-round-000.csv",
    ]);
    const [header, ...lines] = parseCsv((await files[0]?.blob.text()) ?? "");
    expect(header).toEqual([
      "Client",
      "Verdict",
      "Reason",
      "Stage",
      "Spectral flag",
      "Temporal flag",
      "Projected peer score",
      "Peer score",
      "Spectral score",
      "Combined score",
      "Class energy",
    ]);
    expect(lines).toHaveLength(expected.length);
    shown.forEach((row, i) => {
      const cells = lines[i] ?? [];
      const text = within(row)
        .getAllByRole("cell")
        .map((c) => c.textContent);
      const [client, verdict, reasons, stage, spectral, temporal, ...scores] = cells;
      expect(text[0]).toBe(client);
      expect(text[1]).toBe(VERDICTS[verdict as Verdict].label);
      expect(text[2]).toBe(reasonLabel(reasons ?? ""));
      expect(text[3]?.replace(" ", "").toLowerCase()).toBe(stage);
      expect(text[4]).toMatch(`Spectral: ${spectral ?? ""}Temporal: ${temporal ?? ""}`);
      expect(text.slice(5)).toEqual(scores.map((s) => formatScore(Number(s))));
      const recorded = expected.find((c) => c.client_id === client);
      expect(Number(scores[0])).toBe(recorded?.scores.projected_peer);
    });
  });
});

describe("a client that never reached Stage 1", () => {
  it("has no flag in the file either", async () => {
    const user = userEvent.setup();
    const files = catchDownloads();
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round/clients", () =>
        HttpResponse.json(body("clients-small") as never),
      ),
    );
    renderRoute("/clients" + RUN);
    const n = (body("clients-small") as { items: ClientRow[] }).items.length;
    await rows(n);
    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    const [header, ...lines] = parseCsv((await files[0]?.blob.text()) ?? "");
    const at = header?.indexOf("Spectral flag") ?? -1;
    expect(lines.map((l) => l[at])).toEqual(Array<string>(n).fill("not run"));
    vi.restoreAllMocks();
  });
});

describe("the drawer", () => {
  it("draws the client's history as a row of marks, one per recorded round", async () => {
    server.use(
      http.get("*/api/v1/experiments/:exp/clients/:client/history", () =>
        HttpResponse.json(rounds as never),
      ),
    );
    renderRoute(`/clients${RUN}&client=client-04`);
    const dialog = await screen.findByRole("dialog");
    const marks = await within(dialog).findAllByTestId("history-mark");
    expect(marks.map((m) => m.dataset.verdict)).toEqual(rounds.items.map((h) => h.verdict));
    expect(marks.map((m) => Number(m.dataset.value))).toEqual(
      rounds.items.map((h) => h.scores.projected_peer),
    );
    expect(within(dialog).getByRole("img", { name: /2 rounds: quarantined in 2/ })).toBeVisible();
  });

  it("leads from an audit record to its line in the audit log", async () => {
    renderRoute(`/clients${RUN}&client=client-00`);
    const dialog = await screen.findByRole("dialog");
    const newest = auditClient.items.find((a) => a.current === true);
    const link = await within(dialog).findByRole("link", {
      name: `${auditClient.audit_log}:${String((newest?.line ?? 0) + 1)}`,
    });
    expect(link).toHaveAttribute("href", `/audit${RUN}&line=${String(newest?.line)}`);
    expect(
      within(dialog).getByText(`${String(auditClient.earlier)} earlier scorings`),
    ).toBeVisible();
  });
});
