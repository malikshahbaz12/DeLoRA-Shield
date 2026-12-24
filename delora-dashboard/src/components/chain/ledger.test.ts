/**
 * What the ledger says about a round. The rounds are real ones of a local chain: one with a slash
 * after an appeal that was rejected, one whose report was cancelled, one with a client that never
 * showed its update, and one with an open report (scripts/record-fixtures.ts).
 */
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import {
  bridgeRuns,
  chainTime,
  ledgerNow,
  phaseState,
  shownRound,
  standing,
  strandOf,
  type LedgerDetail,
  type LedgerPhase,
  type LedgerRound,
} from "./ledger";
import { byRun } from "./LedgerTrack";

const page = body("chain-rounds") as Schemas["ChainRoundPage"];
const slashed = body("chain-round-slashed") as LedgerDetail;
const missing = body("chain-round-missing") as LedgerDetail;
const cancelled = body("chain-round-cancelled") as LedgerDetail;
const open = body("chain-round-open") as LedgerDetail;
const { bridge } = body("chain-status-ledger") as Schemas["ChainStatus"];

const at = (iso: string | null) => Date.parse(iso ?? "");
/** Within the time to appeal of the open round. */
const NOW = at(open.dispute_deadline_utc) - 42 * 60_000;

/** The open round as it was before: the contracts write the phase of each step. */
const committing: LedgerRound = {
  ...open,
  phase: "commit",
  report_status: null,
  reported: 0,
  committed: 7,
  revealed: 0,
};
const revealing: LedgerRound = { ...committing, phase: "reveal", committed: 10, revealed: 4 };
const queued: LedgerRound = {
  ...committing,
  status: "queued",
  phase: null,
  number: null,
  committed: 0,
};

describe("where a round stands", () => {
  it.each([
    ["slashed", slashed, "done", "4 clients slashed"],
    ["one client", { ...slashed, slashed: 1 }, "done", "1 client slashed"],
    ["cancelled", cancelled, "done", "Report cancelled"],
    ["clean", missing, "done", "Nobody slashed"],
    ["nobody reported in time", { ...missing, outcome: "expired" }, "done", "No report in time"],
    ["reported", open, "active", "Reported"],
    ["appealed", { ...open, report_status: "appealed" }, "active", "Appealed"],
    ["reveals", revealing, "active", "Reveals"],
    ["commits", committing, "active", "Commits"],
    ["queued", queued, "pending", "Waiting"],
    ["given up", { ...open, status: "failed" }, "skipped", "Stopped"],
  ] as [string, LedgerRound, string, string][])("%s", (_case, r, state, word) => {
    expect(standing(r)).toEqual({ state, word });
  });
});

describe("one sentence for a round", () => {
  it("says who lost what and where it went", () => {
    expect(ledgerNow(slashed, NOW)).toEqual({
      text: "4 clients lost their stake. 200 DLORA burned, 200 DLORA shared out among the others that showed their update.",
      left: null,
    });
    expect(ledgerNow({ ...slashed, slashed: 1 }, NOW).text).toMatch(/^1 client lost its stake\./);
  });

  it("says why nobody lost anything", () => {
    expect(ledgerNow(missing, NOW).text).toBe("Nobody was reported, so nobody lost any stake.");
    expect(ledgerNow(cancelled, NOW).text).toMatch(/cancelled after an appeal/);
    expect(ledgerNow({ ...missing, outcome: "expired" }, NOW).text).toMatch(/No report came/);
  });

  it("counts down to the end of the time to appeal, and says when it is over", () => {
    expect(ledgerNow(open, NOW)).toEqual({
      text: "4 clients reported. Each may appeal for another",
      left: "42:00",
    });
    const over = ledgerNow(open, at(open.dispute_deadline_utc) + 1000);
    expect(over.left).toBeNull();
    expect(over.text).toMatch(/the time to appeal is over/);
  });

  it("counts down to the arbiter's decision, and says what its silence means", () => {
    const appealed: LedgerRound = {
      ...open,
      report_status: "appealed",
      appeal_deadline_utc: "2026-12-24T03:59:38Z",
    };
    const waiting = ledgerNow(appealed, at("2026-12-24T03:00:00Z"));
    expect(waiting.text).toMatch(/one of them has appealed/);
    expect(waiting.left).toBe("59:38");
    expect(ledgerNow(appealed, at("2026-12-24T04:00:00Z")).text).toMatch(
      /did not decide in time, so the report is cancelled/,
    );
  });

  it("names what it waits for while clients commit and reveal", () => {
    const during = at(committing.commit_deadline_utc) - 90_000;
    expect(ledgerNow(committing, during)).toEqual({
      text: "7 of 10 clients committed. Commits are open for another",
      left: "1:30",
    });
    const after = at(revealing.reveal_deadline_utc) - 61_000;
    expect(ledgerNow(revealing, after)).toEqual({
      text: "4 of 10 clients showed their update. Reveals are open for another",
      left: "1:01",
    });
    // the chain keeps the word "commit" until somebody sends a transaction; the deadline decides
    expect(ledgerNow({ ...committing, committed: 10 }, after).text).toMatch(/Reveals are open/);
    expect(ledgerNow(revealing, at(revealing.reveal_deadline_utc) + 1000).left).toBeNull();
  });

  it("does not speak of a chain before the round is on it", () => {
    expect(ledgerNow(queued, NOW).text).toMatch(/Its verdicts are there/);
    expect(ledgerNow({ ...queued, status: "open" }, NOW).text).toMatch(/is opening the round/);
    expect(ledgerNow({ ...open, status: "failed" }, NOW).text).toMatch(/stopped at this round/);
  });
});

describe("the phases above the strands", () => {
  const states = (r: LedgerRound, now: number) =>
    (["commit", "reveal", "firewall", "report", "stake"] as LedgerPhase[]).map((p) =>
      phaseState(r, p, now),
    );
  it("follow the round", () => {
    const early = at(committing.commit_deadline_utc) - 1000;
    const later = at(revealing.reveal_deadline_utc) - 1000;
    expect(states(queued, NOW)).toEqual(["pending", "pending", "done", "pending", "pending"]);
    expect(states(committing, early)).toEqual(["active", "pending", "done", "pending", "pending"]);
    expect(states(revealing, later)).toEqual(["done", "active", "done", "pending", "pending"]);
    expect(states(open, NOW)).toEqual(["done", "done", "done", "active", "pending"]);
    expect(states(slashed, NOW)).toEqual(["done", "done", "done", "done", "done"]);
    // a round without a report has skipped that phase
    expect(states(missing, NOW)).toEqual(["done", "done", "done", "skipped", "done"]);
  });
});

describe("the strand of a client", () => {
  const client = (r: LedgerDetail, id: string) => {
    const found = r.client_rows.find((c) => c.client_id === id);
    if (found === undefined) throw new Error(`no ${id}`);
    return strandOf(found, r);
  };
  it("ends burned for a slashed client and free for the others", () => {
    expect(client(slashed, "client-00")).toEqual({
      committed: true,
      revealed: true,
      reported: true,
      end: "burned",
    });
    expect(client(slashed, "client-01").end).toBe("free");
  });
  it("is free again when the report was cancelled", () => {
    expect(client(cancelled, "client-00")).toMatchObject({ reported: true, end: "free" });
  });
  it("is held longer when the client never showed its update", () => {
    expect(client(missing, "client-01")).toEqual({
      committed: true,
      revealed: false,
      reported: false,
      end: "held",
    });
  });
  it("is open while the round is", () => {
    expect(client(open, "client-00")).toMatchObject({ reported: true, end: "open" });
  });
});

describe("the list of rounds", () => {
  const run = (n: number) => page.runs[n]?.run_id ?? "";
  it("stands under the runs, in the order of the API", () => {
    const groups = byRun(page.items);
    expect(groups.map((g) => g.run)).toEqual(page.runs.map((r) => r.run_id));
    expect(groups.map((g) => g.rounds.map((r) => r.number))).toEqual([
      [9, 8, 7],
      [6, 5, 4],
      [3, 2, 1],
    ]);
  });
  it("shows the selected round, else the newest of its run, else the newest of all", () => {
    expect(shownRound(page.items, run(2), "round-001")?.number).toBe(2);
    expect(shownRound(page.items, run(2), "round-017")?.number).toBe(3);
    expect(shownRound(page.items, "another-run", "round-000")?.number).toBe(9);
    expect(shownRound([], run(0), "round-000")).toBeUndefined();
  });
});

describe("the bridge", () => {
  it("gives the difference between the chain's clock and this one", () => {
    expect(chainTime(1_000_000, bridge)).toBe(1_000_000 + 5_751_700);
    expect(chainTime(1_000_000, null)).toBe(1_000_000);
  });
  it("runs unless it is stopped or was never there", () => {
    if (bridge == null) throw new Error("no bridge recorded");
    expect(bridgeRuns(bridge)).toBe(true);
    expect(bridgeRuns({ ...bridge, state: "chain_down" })).toBe(true);
    expect(bridgeRuns({ ...bridge, state: "stopped" })).toBe(false);
    expect(bridgeRuns(null)).toBe(false);
  });
});
