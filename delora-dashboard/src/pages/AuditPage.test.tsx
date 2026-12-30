import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { auditExportUrl } from "../api/queries";
import { ROUTES } from "../app/routes";
import { formatCount, formatHash, formatScore, formatTime } from "../lib/format";
import { VERDICTS, type Verdict } from "../lib/verdicts";
import { parseCsv } from "../test/csv";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";
import { auditQuery } from "./AuditPage";

type Page = Schemas["AuditPage"];
const all = body("audit") as Page;
const current = body("audit-current") as Page;
const older = body("audit-policy") as Page;
const quarantined = body("audit-quarantine") as Page;
const scorings = body("audit-client") as Page;
const line = body("audit-line") as Page;
const EXP = all.experiment_id;

const grid = () => screen.findByRole("grid", { name: "Audit records" });
/** The records on screen, once `n` of them are there. */
async function rows(n: number) {
  const table = await grid();
  await waitFor(() => {
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(n);
  });
  return within(table).getAllByRole("row").slice(1);
}

it("names each record in its last form at once, also while the list of runs is on its way", async () => {
  // Its answer would change the width of the columns under the reader's eyes.
  server.use(http.get("*/api/v1/experiments", () => new Promise<never>(() => undefined)));
  renderRoute("/audit" + RUN);
  await rows(all.items.length);
  const tag = all.items[0]?.run_tag ?? "";
  expect(tag).toContain("|");
  expect(screen.queryByText(tag)).not.toBeInTheDocument();
  expect(screen.getAllByText(tag.slice(tag.indexOf("|") + 1)).length).toBeGreaterThan(0);
});

describe("which scoring of a round counts", () => {
  it("asks the API for one policy and for the current scoring only", () => {
    expect(auditQuery(new URLSearchParams("policy=0.2.0&scoring=current"), null)).toEqual({
      policy: "0.2.0",
      scoring: "current",
    });
    expect(auditQuery(new URLSearchParams("policy=&scoring=earlier"), null)).toEqual({});
  });

  it("marks every record and says how many belong to an earlier scoring", async () => {
    renderRoute("/audit" + RUN);
    const shown = await rows(all.items.length);
    all.items.forEach((r, i) => {
      expect(shown[i]).toHaveTextContent(r.current === true ? "Current" : "Earlier");
    });
    expect(all.earlier).toBeGreaterThan(0);
    expect(
      screen.getByText(
        `${formatCount(all.earlier)} of these ${formatCount(all.total)} records belong to earlier scorings.`,
        { exact: false },
      ),
    ).toBeInTheDocument();
  });

  it("leaves only the current scoring when the switch is on", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/audit" + RUN);
    await rows(all.items.length);
    await user.click(screen.getByRole("switch", { name: "Current scoring only" }));
    expect(router.state.location.search).toContain("scoring=current");
    for (const row of await rows(current.items.length)) expect(row).toHaveTextContent("Current");
    expect(current.earlier).toBe(0);
    expect(screen.queryByText(/belong to earlier scorings/)).not.toBeInTheDocument();
  });

  it("counts the earlier scorings among the filtered records", async () => {
    renderRoute(`/audit${RUN}&verdict=QUARANTINE`);
    await rows(quarantined.items.length);
    expect(
      screen.getByText(
        `${String(quarantined.earlier)} of these ${String(quarantined.total)} records`,
        { exact: false },
      ),
    ).toBeInTheDocument();
  });

  it("filters by the policy that scored, from the versions the run used", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/audit" + RUN);
    await rows(all.items.length);
    await user.click(screen.getByRole("combobox", { name: "Policy" }));
    const options = screen.getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Any policy", ...all.policies]);
    await user.click(screen.getByRole("option", { name: "0.2.0" }));
    expect(router.state.location.search).toContain("policy=0.2.0");
    for (const row of await rows(older.items.length)) expect(row).toHaveTextContent("0.2.0");
  });
});

it("goes back to the start from a link to a later page", async () => {
  const user = userEvent.setup();
  const { router } = renderRoute(`/audit${RUN}&cursor=${String(all.next_cursor)}`);
  await screen.findByText(new RegExp(`records from line ${String((all.next_cursor ?? 0) + 1)}`));
  await user.click(screen.getByRole("button", { name: "First page" }));
  expect(router.state.location.search).not.toContain("cursor=");
  expect(await screen.findByText(/records from line 1$/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
});

describe("lines of the log that are no record", () => {
  const broken = (unreadable: number[]) => {
    server.use(
      http.get("*/api/v1/experiments/:exp/audit", () => HttpResponse.json({ ...all, unreadable })),
    );
  };

  it("are named above the records: an evidence log leaves nothing out in silence", async () => {
    broken([1583]);
    renderRoute("/audit" + RUN);
    const note = await screen.findByText(/^1 line of this log cannot be read: 1584\./);
    expect(note).toHaveTextContent("A run that is cut off can leave half a line");
  });

  it("are counted, and the first few named, where there are many", async () => {
    broken([3, 10, 12, 20, 21, 40, 41]);
    renderRoute("/audit" + RUN);
    expect(
      await screen.findByText(
        /^7 lines of this log cannot be read: 4, 11, 13, 21, 22 and 2 more\./,
      ),
    ).toBeInTheDocument();
  });

  it("are not mentioned where every line is a record", async () => {
    renderRoute("/audit" + RUN);
    await rows(all.items.length);
    expect(screen.queryByText(/cannot be read/)).toBeNull();
  });
});

describe("the log as a file", () => {
  const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");

  it("holds the filters, the order and the columns on screen", async () => {
    const user = userEvent.setup();
    renderRoute(`/audit${RUN}&verdict=QUARANTINE`);
    await rows(quarantined.items.length);
    const columns = [
      "line",
      "timestamp",
      "round_id",
      "client_id",
      "verdict",
      "reasons",
      "score",
      "policy_version",
      "scoring",
      "evidence_hash",
      "run_tag",
    ];
    const query = { verdict: "QUARANTINE" } as const;
    expect(href("Export CSV")).toBe(auditExportUrl(EXP, query, "csv", columns));
    expect(href("Export JSONL")).toBe(auditExportUrl(EXP, query, "jsonl", columns));
    expect(href("Export JSONL")).not.toContain("columns");

    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Evidence" }));
    expect(href("Export CSV")).toBe(
      auditExportUrl(
        EXP,
        query,
        "csv",
        columns.filter((c) => c !== "evidence_hash"),
      ),
    );
  });

  it("leaves the page out of the address: a file holds every matching record", () => {
    const url = auditExportUrl(EXP, { cursor: 50, limit: 50, order: "desc" }, "csv", ["line"]);
    expect(new URL(url, "http://x").searchParams.toString()).toBe(
      "format=csv&order=desc&columns=line",
    );
  });

  it("equals the table, cell by cell", async () => {
    renderRoute(`/audit${RUN}&scoring=current`);
    const table = await grid();
    const shown = await rows(current.items.length);
    const [header, ...lines] = parseCsv(fixture("audit-export-csv").body as string);
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(header);
    expect(lines).toHaveLength(shown.length);
    lines.forEach((cells, i) => {
      const row = shown[i];
      if (row === undefined) throw new Error("row missing");
      const text = within(row)
        .getAllByRole("cell")
        .map((c) => c.textContent);
      const [at, time, round, client, verdict, reasons, score, policy, scoring, hash, run] = cells;
      expect(text[0]).toBe(at);
      expect(text[1]).toBe(formatTime(time ?? "").local);
      expect(text[2]).toBe(round);
      expect(text[3]).toBe(client);
      expect(text[4]).toBe(VERDICTS[verdict as Verdict].label);
      expect(row.querySelector("[data-reasons]")?.getAttribute("title") ?? "").toBe(
        (reasons ?? "").split("; ").join("\n"),
      );
      expect(text[6]).toBe(formatScore(Number(score)));
      expect(text[7]).toBe(policy);
      expect(text[8]?.toLowerCase()).toBe(scoring);
      expect(text[9]).toBe(formatHash(hash ?? ""));
      expect(within(row).getByTitle(run ?? "")).toBeInTheDocument();
    });
  });

  it("is not offered to a role that may not export", async () => {
    server.use(fixtureHandler("auth-me-viewer"));
    renderRoute("/audit" + RUN);
    await rows(all.items.length);
    expect(screen.queryByRole("link", { name: "Export CSV" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Export JSONL" })).not.toBeInTheDocument();
  });
});

describe("one record", () => {
  const first = all.items[0];
  const only = line.items[0];
  if (first === undefined || only === undefined) throw new Error("no audit record was recorded");

  it("shows the whole record as JSON and copies it", async () => {
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    renderRoute(`/audit${RUN}&line=${String(first.line)}`);
    const drawer = await screen.findByRole("dialog");
    const block = await within(drawer).findByTestId("record-json");
    const written: Partial<typeof first> = { ...first };
    delete written.line;
    delete written.current;
    expect(JSON.parse(block.textContent)).toEqual(written);
    await user.click(within(drawer).getByRole("button", { name: "Copy record" }));
    expect(JSON.parse(write.mock.calls[0]?.[0] ?? "")).toEqual(written);
  });

  it("opens from its address although it stands on another page of the log", async () => {
    renderRoute(`/audit${RUN}&line=${String(only.line)}`);
    expect(all.items.some((r) => r.line === only.line)).toBe(false);
    const drawer = await screen.findByRole("dialog", {
      name: `${line.audit_log}:${String(only.line + 1)}`,
    });
    expect(await within(drawer).findByTitle(only.evidence_hash)).toBeInTheDocument();
  });

  it("lists every scoring of the client in that round and goes to each", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`/audit${RUN}&line=${String(first.line)}`);
    const drawer = await screen.findByRole("dialog");
    const table = await within(drawer).findByRole("table", {
      name: `Scorings of ${first.client_id} in ${first.round_id}`,
    });
    const listed = within(table).getAllByRole("row").slice(1);
    expect(listed).toHaveLength(scorings.items.length);
    scorings.items.forEach((r, i) => {
      expect(listed[i]).toHaveTextContent(String(r.line + 1));
      expect(listed[i]).toHaveTextContent(r.policy_version);
      expect(listed[i]).toHaveTextContent(VERDICTS[r.verdict].label);
      expect(listed[i]).toHaveTextContent(r.current === true ? "Current" : "Earlier");
    });
    expect(within(drawer).getByText(/earlier scoring/i)).toBeInTheDocument();
    const next = scorings.items[1];
    await user.click(within(table).getByRole("link", { name: String((next?.line ?? 0) + 1) }));
    expect(router.state.location.search).toContain(`line=${String(next?.line)}`);
  });
});

it("does not call the log a chain: no record holds the hash of the one before it", () => {
  const words = ROUTES.map((r) => r.description).join(" ");
  expect(words).not.toMatch(/hash-chain/);
});
