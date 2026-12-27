/**
 * What the Chain page makes of a chain. The answers are those of a real local Anvil with the
 * project's contracts (test/msw/chain.ts): a clean round, one whose report was cancelled after an
 * appeal, one with a slash, and an open round with one client reported.
 */
import { http, HttpResponse } from "msw/http";
import { encodeEventTopics } from "viem";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Schemas } from "../../api/client";
import { formatMoment } from "../../lib/format";
import { body } from "../../test/fixtures";
import { answerTo, chainHandler } from "../../test/msw/chain";
import { server } from "../../test/msw/server";
import { roundSealsAbi } from "./abi";
import { confirmedEvents, eventFields } from "./chainEvents";
import { roundNow } from "./chainRound";
import type { LedgerDetail } from "./ledger";
import { readChain, type ChainEventRow, type ChainRound } from "./readChain";

const RPC = "http://127.0.0.1:8545";
const status = body("chain-status-anvil") as Schemas["ChainStatus"];

/** The recorded chain runs ahead of the clock; without this the tests would age. */
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-23T17:30:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

const read = (instead: Record<string, unknown> = {}) => {
  server.use(chainHandler(instead));
  return readChain(status, RPC);
};

describe("reading a chain", () => {
  it("lists the events newest first, also within one block", async () => {
    const { events } = await read();
    const inBlock = (block: string) => events.filter((e) => e.block === block).map((e) => e.event);
    // One transaction wrote each of these; the contract emits them in the opposite order.
    expect(inBlock("46")).toEqual(["RoundFinalized", "ReportCancelled", "AppealResolved"]);
    expect(inBlock("62")).toEqual(["SlashingFinalized", "RoundFinalized"]);
    const blocks = events.map((e) => Number(e.block));
    expect(blocks).toEqual([...blocks].sort((a, b) => b - a));
  });

  it("reads the current round: its phase, its clients and the report", async () => {
    const { round, currentRoundId, reporter } = await read();
    expect(currentRoundId).toBe(4n);
    expect(round).toMatchObject({
      id: 4n,
      phase: "VERIFYING",
      modelVersion: "distilbert-lora-r8",
      committed: 3,
      revealed: 2,
      report: { status: "PROPOSED", reported: 1 },
    });
    // the reporter the contract accepts, which is not always the one in the API's settings
    expect(reporter).toBe("0x70997970C51812dc3A010C7d01b50e0d17dc79C8");
  });

  it("counts reveals only while it can see the round from its start", async () => {
    // At block 5070 the 5000 blocks that are read begin at 70: the round was opened at 64.
    const latest = { ...(answerTo("eth_getBlockByNumber") as object), number: "0x13ce" };
    const { round } = await read({ eth_getBlockByNumber: latest, eth_getLogs: [] });
    expect(round?.committed).toBe(3);
    expect(round?.revealed).toBeNull();
  });

  it("takes the later of the chain's clock and the computer's", async () => {
    const chain = (await read()).now;
    expect(chain).toBeGreaterThan(BigInt(Date.parse("2026-12-24T00:00:00Z") / 1000));
    // A quiet local chain has no new block: its last one is not the present.
    vi.setSystemTime(new Date("2027-03-01T00:00:00Z"));
    expect((await read()).now).toBe(BigInt(Date.parse("2027-03-01T00:00:00Z") / 1000));
  });
});

describe("contracts that keep the hash of every round (ADR-028)", () => {
  const seals = `0x${"0".repeat(38)}a5` as const;
  const tableHash = `0x${"ab".repeat(32)}` as const;
  /** The answer to a question about the events of the seals; the recorded chain has none. */
  const log = {
    address: seals,
    topics: encodeEventTopics({ abi: roundSealsAbi, args: { roundId: 4n } }),
    data: tableHash,
    blockNumber: "0x47",
    blockHash: `0x${"1".repeat(64)}`,
    transactionHash: `0x${"2".repeat(64)}`,
    transactionIndex: "0x0",
    logIndex: "0x0",
    removed: false,
  };
  const withSeals = { ...status, contracts: { ...status.contracts, RoundSeals: seals } };

  it("reads the seals too, and puts them in their place among the events", async () => {
    server.use(chainHandler());
    server.use(
      http.post(RPC, async ({ request }) => {
        const {
          id,
          method,
          params = [],
        } = (await request.clone().json()) as {
          id: number;
          method: string;
          params?: (string | { address?: string })[];
        };
        const [first] = params;
        const about = typeof first === "string" ? first : first?.address;
        if (about?.toLowerCase() !== seals) return undefined;
        const result = method === "eth_getCode" ? "0x60" : [log];
        return HttpResponse.json({ jsonrpc: "2.0", id, result });
      }),
    );
    const { events, code } = await readChain(withSeals, RPC);
    expect(code.RoundSeals).toBe(true);
    const seal = events.find((e) => e.event === "RoundSealed");
    expect(seal).toMatchObject({ contract: "RoundSeals", roundId: "4", block: "71" });
    if (seal === undefined) throw new Error("no seal");
    expect(eventFields(seal)).toEqual([
      { name: "verdict table", text: "0xababab…ababab", full: tableHash },
    ]);
    const blocks = events.map((e) => Number(e.block));
    expect(blocks).toEqual([...blocks].sort((a, b) => b - a));
  });

  it("asks older contracts nothing about seals", async () => {
    expect((await read()).events.some((e) => e.contract === "RoundSeals")).toBe(false);
  });
});

describe("the fields of an event", () => {
  const inWords = (e: ChainEventRow) => eventFields(e).map((f) => `${f.name} ${f.text}`);
  const find = (events: readonly ChainEventRow[], event: string, round: string) => {
    const found = events.find((e) => e.event === event && e.roundId === round);
    if (found === undefined) throw new Error(`no ${event} in round ${round}`);
    return found;
  };

  it("gives amounts in the token, not in its smallest unit, and keeps the exact one", async () => {
    const slash = find((await read()).events, "SlashingFinalized", "3");
    expect(inWords(slash)).toEqual(["slashed 1 client", "burned 50 DLORA", "shared 50 DLORA"]);
    // the rounding remainder is burned: visible in the exact value
    expect(eventFields(slash).map((f) => f.full)).toEqual([
      undefined,
      "50.000000000000000002 DLORA",
      "49.999999999999999998 DLORA",
    ]);
  });

  it("gives deadlines as local time and hashes in short", async () => {
    const { events } = await read();
    const at = (seconds: number) => formatMoment(new Date(seconds * 1000).toISOString());
    expect(inWords(find(events, "RoundCreated", "4"))).toEqual([
      "model distilbert-lora-r8",
      `commit until ${at(1798165369)}`,
      `reveal until ${at(1798168969)}`,
    ]);
    expect(inWords(find(events, "AnomalyReportProposed", "4"))).toEqual([
      "reported 0x15d34A…2C6A65",
      `appeal until ${at(1798172573)}`,
      "verdict table 0x21478f…be303a",
      "reporter 0x709979…dc79C8",
    ]);
    expect(inWords(find(events, "AppealResolved", "2"))).toEqual(["appeal upheld"]);
    expect(inWords(find(events, "AnomalyReportAppealed", "2"))).toEqual([
      "client 0x90F79b…93b906",
      `decision until ${at(1798064560)}`,
      "reason my data is skewed, not poisoned",
    ]);
    expect(inWords(find(events, "ReportCancelled", "2"))).toEqual([]);
  });

  it("leaves no raw number or whole hash in any event of the recorded chain", async () => {
    const { events } = await read();
    const seen = new Set(events.map((e) => e.event));
    expect(seen.size).toBe(10);
    for (const e of events) {
      for (const text of inWords(e)) {
        expect(text).not.toMatch(/\d{7,}/);
        expect(text).not.toMatch(/0x[0-9a-fA-F]{20,}/);
      }
      // no name from the source, e.g. metricsHash
      for (const f of eventFields(e)) expect(f.name).toMatch(/^[a-z ]+$/);
    }
  });

  it("names the first of many reported clients and counts the rest", async () => {
    const one = find((await read()).events, "AnomalyReportProposed", "4");
    const nodes = Array.from({ length: 8 }, (_, i) => `0x${String(i).repeat(40)}`);
    const [reported] = eventFields({ ...one, args: { ...one.args, maliciousNodes: nodes } });
    expect(reported?.text).toBe("0x000000…000000, 0x111111…111111, 0x222222…222222 and 5 more");
    expect(reported?.full).toBe(nodes.join(", "));
  });

  it("shortens the long address of a file in the middle, and any long text at its end", async () => {
    const one = find((await read()).events, "UpdateRevealed", "4");
    const cid = "ipfs://bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi";
    const file = eventFields({ ...one, args: { ...one.args, artifactURI: cid } }).at(-1);
    expect(file).toEqual({ name: "file", text: "ipfs://bafybei…5fbzdi", full: cid });
    // a short one is left alone
    expect(eventFields(one).at(-1)).toEqual({ name: "file", text: "ipfs://local-test/4/4" });
    const appeal = find((await read()).events, "AnomalyReportAppealed", "2");
    const plea = "please ".repeat(40);
    const reason = eventFields({ ...appeal, args: { ...appeal.args, reason: plea } }).at(-1);
    expect(reason?.text).toHaveLength(81);
    expect(reason?.full).toBe(plea);
  });

  it("still shows an event it has no words for", () => {
    const unknown: ChainEventRow = {
      key: "k",
      contract: "SlashingEngine",
      event: "SomethingNew",
      roundId: "1",
      block: "9",
      tx: "0x1",
      args: { roundId: 1n, weight: 12n },
      detail: "weight=12",
    };
    expect(inWords(unknown)).toEqual(["weight 12"]);
  });
});

describe("what the current round waits for", () => {
  const T0 = 1_798_161_769n;
  const HOUR = 3600n;
  const round = (over: Partial<ChainRound> = {}): ChainRound => ({
    id: 4n,
    phase: "COMMIT",
    commitDeadline: T0 + HOUR,
    revealDeadline: T0 + 2n * HOUR,
    reportDeadline: T0 + 3n * HOUR,
    modelVersion: "distilbert-lora-r8",
    committed: 3,
    revealed: 0,
    report: null,
    ...over,
  });
  const report = (over: Partial<NonNullable<ChainRound["report"]>> = {}) => ({
    status: "PROPOSED" as const,
    reported: 1,
    disputeDeadline: T0 + 4n * HOUR,
    appealDeadline: 0n,
    ...over,
  });
  const at = (seconds: bigint) => formatMoment(new Date(Number(seconds) * 1000).toISOString());

  it.each<[string, ChainRound, bigint, string]>([
    [
      "commits open",
      round(),
      T0,
      `3 clients have committed. Commits are open until ${at(T0 + HOUR)}.`,
    ],
    [
      "commits open, nobody yet",
      round({ committed: 0 }),
      T0,
      `No client has committed yet. Commits are open until ${at(T0 + HOUR)}.`,
    ],
    [
      // the contract still says COMMIT: it moves on with the first reveal
      "commits over, no reveal yet",
      round(),
      T0 + HOUR + 1n,
      `3 clients committed, none has revealed yet. Reveals are open until ${at(T0 + 2n * HOUR)}.`,
    ],
    [
      "commits over, nobody took part",
      round({ committed: 0 }),
      T0 + HOUR + 1n,
      `No client committed. The operator can close the round after ${at(T0 + 2n * HOUR)}.`,
    ],
    [
      "nobody took part, and the round can be closed",
      round({ committed: 0 }),
      T0 + 2n * HOUR + 1n,
      "No client committed. The operator can close the round.",
    ],
    [
      "reveals open",
      round({ phase: "REVEAL", revealed: 2 }),
      T0 + HOUR + 60n,
      `2 of 3 clients have revealed. Reveals are open until ${at(T0 + 2n * HOUR)}.`,
    ],
    [
      "reveals open, start of the round not in sight",
      round({ phase: "REVEAL", revealed: null }),
      T0 + HOUR + 60n,
      `3 clients committed. Reveals are open until ${at(T0 + 2n * HOUR)}.`,
    ],
    [
      "waiting for a report",
      round({ phase: "REVEAL", revealed: 2 }),
      T0 + 2n * HOUR + 1n,
      `2 of 3 clients revealed. A report can come until ${at(T0 + 3n * HOUR)}; without one the operator closes the round.`,
    ],
    [
      "nobody revealed",
      round(),
      T0 + 2n * HOUR + 1n,
      "3 clients committed and none revealed, so nobody can be reported. The operator can close the round.",
    ],
    [
      "no report in time",
      round({ phase: "REVEAL", revealed: 2 }),
      T0 + 3n * HOUR + 1n,
      "No report came in time, so nobody can be slashed. The operator can close the round.",
    ],
    [
      "reported",
      round({ phase: "VERIFYING", revealed: 2, report: report() }),
      T0 + 3n * HOUR,
      `1 client is reported and may appeal until ${at(T0 + 4n * HOUR)}.`,
    ],
    [
      "several reported",
      round({ phase: "VERIFYING", revealed: 3, report: report({ reported: 2 }) }),
      T0 + 3n * HOUR,
      `2 clients are reported and may appeal until ${at(T0 + 4n * HOUR)}.`,
    ],
    [
      "time to appeal over",
      round({ phase: "VERIFYING", revealed: 2, report: report() }),
      T0 + 4n * HOUR + 1n,
      "1 client is reported and the time to appeal is over. Anyone can now carry out the slash.",
    ],
    [
      "appealed",
      round({
        phase: "VERIFYING",
        report: report({ status: "APPEALED", appealDeadline: T0 + 5n * HOUR }),
      }),
      T0 + 4n * HOUR,
      `1 client is reported and there is an appeal. The arbiter decides until ${at(T0 + 5n * HOUR)}.`,
    ],
    [
      "nobody decided the appeal",
      round({
        phase: "VERIFYING",
        report: report({ status: "APPEALED", appealDeadline: T0 + 5n * HOUR }),
      }),
      T0 + 5n * HOUR + 1n,
      "The arbiter did not decide in time. Anyone can now cancel the report; nobody is slashed.",
    ],
    [
      "slashed",
      round({ phase: "FINALIZED", report: report({ status: "EXECUTED" }) }),
      T0 + 5n * HOUR,
      "Closed. 1 client lost its stake.",
    ],
    [
      "cancelled",
      round({ phase: "FINALIZED", report: report({ status: "CANCELLED" }) }),
      T0 + 5n * HOUR,
      "Closed. The report was cancelled and nobody lost any stake.",
    ],
    [
      "clean",
      round({ phase: "FINALIZED" }),
      T0 + 5n * HOUR,
      "Closed without a report. Nobody lost any stake.",
    ],
    [
      "report not readable",
      round({ phase: "VERIFYING" }),
      T0 + 3n * HOUR,
      "Clients are reported; the report could not be read.",
    ],
  ])("%s", (_case, r, now, sentence) => {
    expect(roundNow(r, now).text).toBe(sentence);
  });

  it("gives the time it waits for, so that the page can show it in UTC too", () => {
    expect(roundNow(round(), T0).until).toBe(T0 + HOUR);
    expect(roundNow(round({ phase: "FINALIZED" }), T0).until).toBeNull();
  });
});

describe("the same events as the bridge has confirmed them", () => {
  const slashed = body("chain-round-slashed") as LedgerDetail;
  const events = confirmedEvents(slashed);

  it("lists what the direct reading lists, newest first", () => {
    expect(events[0]).toMatchObject({
      event: "SlashingFinalized",
      contract: "SlashingEngine",
      roundId: "3",
      block: "117",
    });
    expect(events.at(-1)?.event).toBe("RoundCreated");
    const count = (name: string) => events.filter((e) => e.event === name).length;
    expect(count("CommitmentRecorded")).toBe(10);
    expect(count("UpdateRevealed")).toBe(10);
    // the vault tells of the same slash client by client; the direct reading does not ask it
    expect(count("StakeSlashed")).toBe(0);
    expect(slashed.events.some((e) => e.name === "StakeSlashed")).toBe(true);
    expect(new Set(events.map((e) => e.key)).size).toBe(events.length);
  });

  it("reads the numbers, which the API writes as text, exactly", () => {
    const [last] = events;
    if (last === undefined) throw new Error("no event");
    expect(last.args.burned).toBe(200_000_000_000_000_000_002n);
    expect(last.detail).toBe(
      "slashedNodes=4, burned=200000000000000000002, redistributed=199999999999999999998",
    );
    expect(eventFields(last).map((f) => `${f.name} ${f.text}`)).toEqual([
      "slashed 4 clients",
      "burned 200 DLORA",
      "shared 200 DLORA",
    ]);
  });

  it("shows a deadline as a time and leaves words alone", () => {
    const report = events.find((e) => e.event === "AnomalyReportProposed");
    if (report === undefined) throw new Error("no report");
    const until = eventFields(report).find((f) => f.name === "appeal until");
    expect(until?.text).toBe(formatMoment(slashed.dispute_deadline_utc));
    const appeal = events.find((e) => e.event === "AnomalyReportAppealed");
    if (appeal === undefined) throw new Error("no appeal");
    expect(eventFields(appeal).find((f) => f.name === "reason")?.text).toBe(
      "My data are unusual, not poisoned.",
    );
  });
});
