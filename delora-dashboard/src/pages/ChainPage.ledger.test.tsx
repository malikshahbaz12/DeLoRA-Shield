/**
 * P5-09: the Chain page once a bridge settles rounds on the contracts. The answers are those of the
 * API beside a small local chain (scripts/record-fixtures.ts): three rehearsal runs, with a slash
 * after an appeal that was rejected, a report that was cancelled, and a report that is still open.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import type { DeloraEvent } from "../api/events";
import type { LedgerDetail } from "../components/chain/ledger";
import { checkEvidence } from "../components/chain/RoundOnChain";
import { catchDownloads } from "../test/csv";
import { body } from "../test/fixtures";
import { chainHandler } from "../test/msw/chain";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";
import { open as connect, say, stubWebSocket } from "../test/socket";

const RPC = "http://127.0.0.1:8545";
const status = body("chain-status-ledger") as Schemas["ChainStatus"];
const page = body("chain-rounds") as Schemas["ChainRoundPage"];
const slashed = body("chain-round-slashed") as LedgerDetail;
const missing = body("chain-round-missing") as LedgerDetail;
const cancelled = body("chain-round-cancelled") as LedgerDetail;
const waiting = body("chain-round-open") as LedgerDetail;
/** Of another chain, whose contracts keep a seal of every round (ADR-028); nobody was reported. */
const clean = body("chain-round-sealed") as LedgerDetail;

const at = (r: Schemas["ChainRoundRow"]) =>
  `?${new URLSearchParams({ exp: r.run_id, round: r.round_id }).toString()}`;

/** The time to appeal of the open round ends at this moment of the chain. */
const DISPUTE_END = Date.parse(waiting.dispute_deadline_utc ?? "");
/** This computer's clock when the chain, which runs ahead, still leaves 42 minutes. */
const NOW = DISPUTE_END - 42 * 60_000 - (status.bridge?.clock_offset_s ?? 0) * 1000;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: NOW });
});
afterEach(() => {
  live = false;
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const answers = (path: string, value: unknown) =>
  http.get(apiBaseUrl() + path, () => HttpResponse.json(value as never));

/** Whether the page hears the events of the API. */
let live = false;

/** The page on the recorded ledger; `first` answers before the recorded API does. */
function show(url: string, ...first: Parameters<typeof server.use>) {
  server.use(
    ...first,
    fixtureHandler("chain-status-ledger"),
    fixtureHandler("experiments-ledger"),
    chainHandler(),
  );
  return renderRoute("/chain" + url, undefined, { live });
}

const track = () => screen.findByRole("group", { name: "Rounds on the chain" });
const strands = () =>
  screen.findByRole("table", {
    name: "The clients of the round, from their commitment to their stake",
  });
const client = async (id: string) => {
  const row = within(await strands()).getByRole("rowheader", { name: new RegExp(`^${id}`) });
  const cells = row.closest("tr")?.querySelectorAll("td") ?? [];
  const [commit, reveal, firewall, report, stake] = [...cells].map((c) => c.textContent);
  return { commit, reveal, firewall, report, stake };
};
const phase = async (name: string) =>
  within(await strands()).getByRole("columnheader", { name: new RegExp(`^${name}:`) });
const tile = async (label: string) => {
  const strip = await screen.findByRole("group", { name: "Chain" });
  const found = (await within(strip).findByText(label)).parentElement;
  if (found === null) throw new Error(`no tile ${label}`);
  return found;
};

describe("a round with a slash", () => {
  it("says in one sentence who lost what and where it went", async () => {
    show(at(slashed));
    expect(
      await screen.findByText(
        "4 clients lost their stake. 200 DLORA burned, 200 DLORA shared out among the others that showed their update.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /^Round 3 closed, 4 clients lost / }),
    ).toBeInTheDocument();
    // nothing counts down in a closed round
    expect(screen.queryByRole("timer")).toBeNull();
  });

  it("follows each client from its hash to its stake, in words as well as in marks", async () => {
    show(at(slashed));
    await strands();
    expect(await client("client-00")).toMatchObject({
      firewall: "Blocked",
      report: "Appealed", // the arbiter rejected it, so the stake is gone all the same
      stake: "100 →  before, now 0",
    });
    expect(await client("client-02")).toMatchObject({ report: "Reported" });
    expect(await client("client-01")).toMatchObject({
      firewall: "Allowed",
      report: "not reported",
      stake: "100 →  before, now 133.333",
    });
    // the exact amount is there for whoever points at it
    expect(within(await strands()).getAllByTitle("133.333333333333333333")).toHaveLength(6);
    // the update that was shown is the one the firewall judged
    const c = slashed.client_rows[0];
    expect(c?.revealed_sha256).toBe(c?.judged_sha256);
    expect(within(await strands()).getByTitle(c?.revealed_sha256 ?? "")).toBeInTheDocument();
  });

  it("opens a client's page for this very round", async () => {
    show(at(slashed));
    const link = within(await strands()).getByRole("link", { name: "client-00" });
    const to = new URL(link.getAttribute("href") ?? "", "http://console");
    expect(to.pathname).toBe("/clients");
    expect(Object.fromEntries(to.searchParams)).toEqual({
      exp: slashed.run_id,
      round: "round-002",
      client: "client-00",
    });
  });

  it("marks every phase as done", async () => {
    show(at(slashed));
    for (const name of ["Commit", "Reveal", "Firewall", "Report", "Stake"])
      expect(await phase(name)).toHaveAttribute("data-state", "done");
    expect(await phase("Commit")).toHaveTextContent("10 of 10");
    expect(await phase("Firewall")).toHaveTextContent("off the chain");
    expect(await phase("Report")).toHaveTextContent("4 reported");
  });
});

describe("the evidence behind a report", () => {
  it("is worked out in the browser and fits the recorded reports", () => {
    for (const r of [slashed, cancelled, waiting])
      expect(checkEvidence(r.evidence).fits).toBe(true);
    // without a report there is nothing on the chain to hold it against
    expect(checkEvidence(missing.evidence)).toEqual({
      worked: missing.evidence.table_hash,
      fits: null,
    });
  });

  it("does not fit a table that was changed, by a single verdict or by one of the two hashes", () => {
    const { evidence } = slashed;
    const table = evidence.table.replace("BLOCK", "ALLOW");
    expect(table).not.toBe(evidence.table);
    expect(checkEvidence({ ...evidence, table }).fits).toBe(false);
    const other = `0x${"0".repeat(64)}`;
    expect(checkEvidence({ ...evidence, table_hash: other }).fits).toBe(false);
    expect(checkEvidence({ ...evidence, reported_hash: other }).fits).toBe(false);
  });

  it("shows both hashes and what the round cost", async () => {
    show(at(slashed));
    const box = await screen.findByRole("region", { name: "Evidence" });
    expect(box).toHaveTextContent("The table is the one that was reported.");
    expect(within(box).getAllByTitle(slashed.evidence.table_hash)).toHaveLength(2);
    expect(box).toHaveTextContent("Transactions23");
    expect(box).toHaveTextContent("Gas used2,914,614");
  });

  it("raises the alarm when the table was changed after the report", async () => {
    const forged = {
      ...slashed,
      evidence: { ...slashed.evidence, table: slashed.evidence.table.replace("BLOCK", "ALLOW") },
    };
    show(
      at(slashed),
      answers(`/api/v1/chain/rounds/${slashed.run_id}/${slashed.round_id}`, forged),
    );
    const box = await screen.findByRole("region", { name: "Evidence" });
    expect(within(box).getByRole("alert")).toHaveTextContent("It was changed after the report.");
  });

  describe("with the seal of the round (ADR-028)", () => {
    const sealed = (r: LedgerDetail, change: Partial<LedgerDetail["evidence"]> = {}) => ({
      ...r,
      evidence: { ...r.evidence, sealed_hash: r.evidence.table_hash, ...change },
    });
    const box = async (r: LedgerDetail) => {
      show(
        at(r),
        answers(`/api/v1/chain/rounds/${r.run_id}/${r.round_id}`, r),
        answers("/api/v1/chain/rounds", { ...page, items: [r, ...page.items] }),
      );
      const region = await screen.findByRole("region", { name: "Evidence" });
      await within(region).findByText("Hash sealed on the chain");
      return region;
    };

    it("checks a round in which nobody was reported", async () => {
      const evidence = await box(clean);
      expect(evidence).toHaveTextContent("The table is the one that was sealed.");
      expect(evidence).toHaveTextContent("No report");
      expect(evidence).not.toHaveTextContent("does not hold the hash");
      expect(within(evidence).getAllByTitle(clean.evidence.table_hash)).toHaveLength(2);
    });

    it("holds the table against both, the seal and the report", async () => {
      expect(await box(sealed(slashed))).toHaveTextContent(
        "The table is the one that was sealed and reported.",
      );
    });

    it("raises the alarm when the table was changed after the seal", async () => {
      const table = clean.evidence.table.replace("QUARANTINE", "ALLOW");
      const evidence = await box({ ...clean, evidence: { ...clean.evidence, table } });
      expect(within(evidence).getByRole("alert")).toHaveTextContent(
        "The table is not the one that was sealed. It was changed after the seal.",
      );
    });

    it("does not fit when the seal and the report disagree", () => {
      const other = `0x${"0".repeat(64)}`;
      expect(checkEvidence(sealed(slashed, { sealed_hash: other }).evidence).fits).toBe(false);
      expect(checkEvidence(sealed(slashed, { reported_hash: other }).evidence).fits).toBe(false);
      expect(checkEvidence(sealed(slashed).evidence).fits).toBe(true);
    });
  });

  it("gives the table to take away, byte for byte", async () => {
    const files = catchDownloads();
    show(at(slashed));
    await userEvent.click(await screen.findByRole("button", { name: "Verdict table" }));
    expect(files[0]?.name).toBe(`verdicts-${slashed.run_id}-round-002.json`);
    expect(await files[0]?.blob.text()).toBe(slashed.evidence.table);
  });
});

describe("rounds that end another way", () => {
  it("tells apart a client that never showed its update from one that was reported", async () => {
    show(at(missing));
    expect(
      await screen.findByText("Nobody was reported, so nobody lost any stake."),
    ).toBeInTheDocument();
    expect(await client("client-01")).toMatchObject({
      reveal: "Not shown",
      firewall: "Rejected",
      report: "not reported",
      stake: "100, held longer",
    });
    expect(await client("client-00")).toMatchObject({ firewall: "Quarantined", stake: "100" });
    expect(await phase("Report")).toHaveAttribute("data-state", "skipped");
    expect(await phase("Report")).toHaveTextContent("nobody");
    expect(screen.getByRole("region", { name: "Evidence" })).toHaveTextContent("No report");
  });

  it("says that a report was cancelled after an appeal", async () => {
    show(at(cancelled));
    expect(await screen.findByText(/cancelled after an appeal/)).toBeInTheDocument();
    expect(await client("client-00")).toMatchObject({ report: "Appealed", stake: "100" });
  });
});

describe("an open round", () => {
  it("counts down by the chain's clock, and says why a local chain does not wait", async () => {
    show(at(waiting));
    const timer = await screen.findByRole("timer");
    expect(timer).toHaveTextContent("42:00");
    expect(timer.parentElement).toHaveTextContent(
      "4 clients reported. Each may appeal for another 42:00. This is a local chain: the bridge moves its clock forward instead of waiting.",
    );
    expect(await phase("Report")).toHaveAttribute("aria-current", "step");
    expect(await phase("Stake")).toHaveAttribute("data-state", "pending");
    expect(await client("client-00")).toMatchObject({ report: "Reported", stake: "100 locked" });
  });

  it("goes on by itself when the bridge has done the next step", async () => {
    stubWebSocket();
    live = true;
    let settled = false;
    const path = `/api/v1/chain/rounds/${waiting.run_id}/${waiting.round_id}`;
    show(
      at(waiting),
      http.get(apiBaseUrl() + path, () =>
        HttpResponse.json(
          (settled
            ? { ...waiting, status: "settled", phase: "finalized", outcome: "cancelled" }
            : waiting) as never,
        ),
      ),
    );
    await screen.findByRole("timer");
    settled = true;
    connect();
    say({
      ...(body("events-lab-job") as DeloraEvent[])[0],
      type: "chain.round.updated",
      experiment: waiting.run_id,
      round: waiting.round_id,
      payload: { run_id: waiting.run_id, round_id: waiting.round_id, phase: "finalized" },
    } as DeloraEvent);
    expect(await screen.findByText(/cancelled after an appeal/)).toBeInTheDocument();
    expect(screen.queryByRole("timer")).toBeNull();
  });

  it("says that it stands still while the bridge is stopped, and how to go on", async () => {
    const stopped = { ...status, bridge: { ...status.bridge, state: "stopped" } };
    show(at(waiting), answers("/api/v1/chain/status", stopped));
    const told = await screen.findByText(
      "The bridge is not running, so the open rounds stand still.",
    );
    expect(told.closest("[role=status]")).toHaveTextContent("make bridge");
    expect(screen.getByRole("button", { name: "Copy command make bridge" })).toBeInTheDocument();
    expect(await tile("Bridge")).toHaveTextContent("Stopped");
    // nobody moves the clock now
    await screen.findByRole("timer");
    expect(screen.queryByText(/moves its clock forward/)).toBeNull();
  });

  it("shows the step the bridge gave up, its reason and the command to try again", async () => {
    const [first, ...rest] = waiting.steps;
    const failed = {
      ...waiting,
      status: "failed",
      error: "propose_report failed",
      steps: [{ ...first, step: "propose_report", status: "failed", error: "no gas" }, ...rest],
    };
    show(
      at(waiting),
      answers(`/api/v1/chain/rounds/${waiting.run_id}/${waiting.round_id}`, failed),
    );
    const box = await screen.findByRole("region", { name: "What went wrong" });
    expect(box).toHaveTextContent("propose_report: no gas");
    expect(
      within(box).getByRole("button", {
        name: `Copy command delora-bridge retry --run ${waiting.run_id}`,
      }),
    ).toBeInTheDocument();
  });

  it("offers nothing to try again in a round that is over", async () => {
    const [first, ...rest] = slashed.steps;
    const over = {
      ...slashed,
      steps: [{ ...first, step: "reveal", status: "failed", error: "WindowExpired" }, ...rest],
    };
    show(at(slashed), answers(`/api/v1/chain/rounds/${slashed.run_id}/${slashed.round_id}`, over));
    const box = await screen.findByRole("region", { name: "What went wrong" });
    expect(box).toHaveTextContent("reveal: WindowExpired");
    expect(box).toHaveTextContent("The round ended without them.");
    expect(within(box).queryByRole("button")).toBeNull();
  });
});

describe("the track of rounds", () => {
  it("lists every round under its run, newest first, with how it ended", async () => {
    show(at(slashed));
    const rounds = within(await track()).getAllByRole("button");
    expect(rounds).toHaveLength(page.items.length);
    const said = (n: number) => rounds.find((b) => b.textContent.startsWith(`Round ${String(n)}`));
    expect(said(9)).toHaveTextContent("Reported");
    expect(said(6)).toHaveTextContent("Report cancelled");
    expect(said(5)).toHaveTextContent("Nobody slashed");
    expect(said(3)).toHaveTextContent("4 clients slashed");
    expect(said(3)).toHaveAttribute("aria-pressed", "true");
    expect(within(await track()).getAllByRole("heading", { level: 3 })).toHaveLength(3);
  });

  it("is walked with the arrow keys, and what it opens is open on every page", async () => {
    const { router } = show(at(slashed));
    const third = within(await track()).getByRole("button", { pressed: true });
    third.focus();
    await userEvent.keyboard("{ArrowDown}");
    await waitFor(() => {
      expect(router.state.location.search).toBe(at(missing));
    });
    expect(
      await screen.findByRole("heading", { name: "Round 2 closed without a slash" }),
    ).toBeInTheDocument();
    expect(within(await track()).getByRole("button", { pressed: true })).toHaveFocus();
    // only one stop for the Tab key in the whole list
    const stops = within(await track())
      .getAllByRole("button")
      .filter((b) => b.tabIndex === 0);
    expect(stops).toHaveLength(1);
  });

  it("shows the newest round, and says so, when the selected run is not on the chain", async () => {
    show(RUN);
    const told = await screen.findByText("The selected run is not on the chain.");
    expect(told.parentElement).toHaveTextContent(
      "delora-bridge attach --run e2_detection--backdoor-r0_4-a0_5-s0",
    );
    expect(await screen.findByRole("heading", { name: "Round 9: reported" })).toBeInTheDocument();
  });

  describe("when the selected run is attached and its turn has not come", () => {
    const run = "e2_detection--backdoor-r0_4-a0_5-s0";
    const attached = (more: Partial<Schemas["ChainRun"]> = {}) =>
      answers("/api/v1/chain/rounds", {
        ...page,
        runs: [
          { run_id: run, attached_by: "cli", first_round: null, problem: null, ...more },
          ...page.runs,
        ],
      });
    const told = async () => {
      const title = await screen.findByText("The selected run is not on the chain yet.");
      return title.parentElement;
    };

    it("says that it waits, and does not ask to attach it again", async () => {
      show(RUN, attached());
      const text = await told();
      expect(text).toHaveTextContent(/is attached to the bridge, which settles the oldest rounds/);
      expect(text).not.toHaveTextContent("delora-bridge attach");
      expect(screen.queryByText("The selected run is not on the chain.")).toBeNull();
    });

    it("gives the reason when the bridge cannot settle it", async () => {
      show(RUN, attached({ problem: "the files of round-000 are missing" }));
      expect(await told()).toHaveTextContent(
        "The bridge does not go on with it: the files of round-000 are missing",
      );
    });

    it("says how to go on while the bridge is stopped", async () => {
      show(
        RUN,
        attached(),
        answers("/api/v1/chain/status", {
          ...status,
          bridge: status.bridge && { ...status.bridge, state: "stopped" },
        }),
      );
      const text = await told();
      expect(text).toHaveTextContent(/the bridge is not running/);
      expect(text).toHaveTextContent("make bridge");
    });
  });
});

describe("the strip and the rules", () => {
  it("adds up the ledger", async () => {
    show(at(slashed));
    await waitFor(async () => {
      expect(await tile("Rounds settled")).toHaveTextContent("8of 9 rounds, 1 to go");
    });
    expect(await tile("Slashed stake")).toHaveTextContent("400DLORA200 burned, 200 shared out");
    expect(await tile("Bridge")).toHaveTextContent("Runningsettles the attached runs");
    // the bridge moved the clock of this local chain; a reader must know that
    expect(await tile("Latest block")).toHaveTextContent("clock moved 1 h 35 min ahead");
  });

  it("names the rules of the contracts and who holds the three roles", async () => {
    show(at(slashed));
    const rules = await screen.findByRole("region", { name: "Rules" });
    expect(rules).toHaveTextContent("Stake of a client, at least100 DLORA");
    expect(rules).toHaveTextContent("Clients in a round, at most64");
    const roles = screen.getByRole("region", { name: "Roles" });
    for (const address of [status.rules?.operator, status.rules?.reporter, status.rules?.arbiter])
      expect(within(roles).getByTitle(address ?? "")).toBeInTheDocument();
  });
});

describe("before the first round, and without the chain", () => {
  const empty = { ...page, items: [], total: 0, settled: 0, runs: [] };
  const none = { ...(body("chain-slashes") as Schemas["ChainSlashes"]), items: [] };

  it("offers a rehearsal while no run is attached", async () => {
    show(
      RUN,
      answers("/api/v1/chain/rounds", empty),
      answers("/api/v1/chain/slashes", { ...none, confiscated: "0" }),
    );
    expect(await screen.findByText(/no run is settled on them yet/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy command make rehearse" })).toBeInTheDocument();
    expect(await tile("Slashed stake")).toHaveTextContent("0DLORAnobody has lost any stake");
  });

  it("waits for the first verdicts of an attached run", async () => {
    show(RUN, answers("/api/v1/chain/rounds", { ...empty, runs: page.runs.slice(0, 1) }));
    expect(await screen.findByText(/has no verdicts yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Copy command make rehearse" })).toBeNull();
  });

  it("keeps the record when the browser cannot reach the chain itself", async () => {
    show(
      at(slashed),
      http.post(RPC, () => HttpResponse.error()),
    );
    expect(await screen.findByText("This browser does not reach the chain.")).toBeInTheDocument();
    expect(screen.queryByText("The chain does not answer")).toBeNull();
    expect(
      await screen.findByRole("heading", { name: "Events of this round" }),
    ).toBeInTheDocument();
    const grid = await screen.findByRole("grid", { name: "Chain events" });
    const rows = within(grid).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("SlashingFinalized");
    expect(rows[0]).toHaveTextContent("burned 200 DLORA");
    // the block is then the one the bridge has read
    expect(await tile("Latest block")).toHaveTextContent("343");
  });
});

describe("the validators of a round (ADR-026)", () => {
  const vote = (validator: string, agrees: boolean, note = "") => ({
    validator,
    address: "0x" + validator.length.toString(16).padStart(40, "0"),
    agrees,
    note,
    voted_utc: "2026-12-27T10:00:00Z",
  });

  it("names who signed and why another refused", async () => {
    const votes = {
      needed: 2,
      open: true,
      items: [vote("ada", true), vote("benno", false, "nobody revealed the file of client-03")],
    };
    show(
      at(slashed),
      answers(`/api/v1/chain/rounds/${slashed.run_id}/${slashed.round_id}`, { ...slashed, votes }),
    );
    const part = await screen.findByRole("region", { name: "Validators" });
    expect(part).toHaveTextContent(/needs 2 signatures and has 1; it waits for the others/);
    expect(part).toHaveTextContent(/refused: nobody revealed the file of client-03/);
  });

  it("says nothing about validators where there are none", async () => {
    show(at(slashed));
    await strands();
    expect(screen.queryByRole("region", { name: "Validators" })).not.toBeInTheDocument();
  });
});
