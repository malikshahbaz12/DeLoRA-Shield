import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import {
  detectionWords,
  firstFlagged,
  highestScore,
  matrixLayout,
  runScore,
  stakeRows,
  tapePlaces,
  tapeSentence,
} from "./attackModel";

type RunAttacks = Schemas["RunAttacks"];
const recorded = body("attacks") as RunAttacks;
const session = body("attacks-session") as RunAttacks;
const sleeper = body("attacks-sleeper") as RunAttacks;
const small = body("attacks-small") as RunAttacks;
const unscreened = body("attacks-unscreened") as RunAttacks;

const total = (l: ReturnType<typeof matrixLayout>, rounds: number) =>
  l.client + l.round * rounds + l.scores;

/** The matrix across the page at 1440 and at 1280 px. */
const WIDE = 1166;
const LAPTOP = 1006;

describe("matrixLayout: the width of a round's column follows the number of rounds", () => {
  it("fills the width with one round and leaves none of it empty", () => {
    const one = matrixLayout(670, 1, true);
    expect(one.form).toBe("ruler");
    expect(total(one, 1)).toBeCloseTo(670);
  });

  it.each([WIDE, LAPTOP])("fits every run of 1 to 20 rounds into %i px", (width) => {
    for (let n = 1; n <= 20; n++) {
      expect(total(matrixLayout(width, n, true), n)).toBeLessThanOrEqual(width + 0.001);
      expect(total(matrixLayout(width, n, false), n)).toBeCloseTo(width);
    }
  });

  it("says less in a cell as the columns become narrow, never the other way round", () => {
    const order = ["ruler", "word", "score", "icon"];
    const forms = Array.from({ length: 20 }, (_, i) => matrixLayout(WIDE, i + 1, true).form);
    expect(forms.map((f) => order.indexOf(f))).toEqual(
      forms.map((f) => order.indexOf(f)).sort((a, b) => a - b),
    );
    expect(new Set(forms)).toEqual(new Set(order));
    expect(forms[3]).toBe("ruler"); // four rounds
    expect(forms[19]).toBe("icon"); // twenty
  });

  it("gives the scores of the shown round a column of their own where the cells have no ruler", () => {
    expect(matrixLayout(WIDE, 4, true).scores).toBe(0);
    expect(matrixLayout(WIDE, 6, true).scores).toBeGreaterThan(0);
    expect(matrixLayout(WIDE, 6, false).scores).toBe(0);
  });

  it("keeps an icon's width on a phone, where the matrix scrolls", () => {
    const phone = matrixLayout(358, 20, true);
    expect(phone.form).toBe("icon");
    expect(phone.round).toBeGreaterThanOrEqual(24);
    expect(phone.client).toBeLessThan(matrixLayout(LAPTOP, 20, true).client);
    // one round needs no scrolling there
    expect(total(matrixLayout(358, 1, true), 1)).toBeCloseTo(358);
  });
});

describe("tapePlaces", () => {
  it("gives a client one place for the whole run, in the order of the ids", () => {
    const places = tapePlaces(session.rounds);
    expect([...places.keys()]).toEqual([
      ...Array.from({ length: 8 }, (_, i) => `node-0${String(i + 1)}`),
      ...Array.from({ length: 4 }, (_, i) => `ring-0${String(i + 1)}`),
    ]);
    expect([...places.values()]).toEqual(Array.from({ length: 12 }, (_, i) => i));
  });

  it("orders ids by number, not by text, and never by who attacked", () => {
    const ids = ["node-10", "node-2", "node-1"];
    const first = recorded.rounds[0];
    if (first === undefined) throw new Error("no round");
    const cell = first.clients[0];
    if (cell === undefined) throw new Error("no client");
    const rounds = [{ ...first, clients: ids.map((client_id) => ({ ...cell, client_id })) }];
    expect([...tapePlaces(rounds).keys()]).toEqual(["node-1", "node-2", "node-10"]);
  });
});

describe("runScore", () => {
  it("is the score the threshold is compared with", () => {
    const score = runScore(recorded.rounds);
    expect(score).toMatchObject({ key: "projected_peer", perClient: true });
    const values = recorded.rounds.flatMap((r) => r.clients.map((c) => c.score ?? 0));
    expect(score?.max).toBe(Math.max(...values));
  });

  it("is the spectral score, without a threshold, when the threshold is on the whole round", () => {
    expect(runScore(sleeper.rounds)).toMatchObject({ key: "spectral", perClient: false });
  });

  it("does not exist when Stage 1 never ran or nobody judged the run", () => {
    expect(runScore(small.rounds)).toBeNull();
    expect(runScore(unscreened.rounds)).toBeNull();
  });
});

describe("stakeRows: what the attack cost on the chain", () => {
  const ledger = body("attacks-ledger") as RunAttacks;
  const ring = ["client-00", "client-02", "client-03", "client-05"];

  it("lists the clients that lost their stake, with what they really were", () => {
    expect(stakeRows(ledger, true)).toEqual(
      ring.map((client) => ({ client, actual: "sybil_ring", lost: "100" })),
    );
  });

  it("does not say who attacked while the ground truth is hidden", () => {
    expect(stakeRows(ledger, false)).toEqual(
      ring.map((client) => ({ client, actual: null, lost: "100" })),
    );
  });

  it("also names an attacker that kept its stake: Quarantined costs nothing", () => {
    const stake = ledger.stake;
    if (stake == null) throw new Error("no stake recorded");
    const kept = { ...ledger, stake: { ...stake, lost: { "client-02": "100" } } };
    expect(stakeRows(kept, true).map((r) => [r.client, r.lost])).toEqual([
      ["client-00", null],
      ["client-02", "100"],
      ["client-03", null],
      ["client-05", null],
    ]);
    // without the ground truth there is nothing to say about the others
    expect(stakeRows(kept, false).map((r) => r.client)).toEqual(["client-02"]);
  });

  it("is empty for a run that is not on a chain", () => {
    expect(recorded.stake ?? null).toBeNull();
    expect(stakeRows({ ...recorded, stake: null }, false)).toEqual([]);
  });
});

describe("the words of the monitor", () => {
  it("says a round of the attack the way people say it", () => {
    expect(detectionWords(1)).toBe("In the attack's first round");
    expect(detectionWords(3)).toBe("In the attack's third round");
    expect(detectionWords(12)).toBe("In round 12 of the attack");
    expect(detectionWords(null)).toBeNull();
  });

  it("describes each round's trace", () => {
    const round = recorded.rounds[0];
    const t = round?.threshold?.value ?? 0;
    const above = round?.clients.filter((c) => (c.score ?? 0) > t).length;
    expect(round && tapeSentence(round)).toBe(
      `round-000: ${String(above)} of ${String(round?.clients.length)} scored clients above the threshold 0.285`,
    );
    const v1 = sleeper.rounds[2];
    expect(v1 && tapeSentence(v1)).toBe(
      "round-002: 8 of 20 clients flagged; the threshold is on the whole round",
    );
    // the policy of a calibration run: the score is there, the threshold is not
    expect(round && tapeSentence({ ...round, threshold: null })).toBe(
      "round-000: 20 clients, only measured: the policy sets no threshold",
    );
    const few = small.rounds[0];
    expect(few && tapeSentence(few)).toBe("round-000: Stage 1 did not run");
    const none = unscreened.rounds[0];
    expect(none && tapeSentence(none)).toBe("round-000: no verdicts");
  });

  it("finds the highest score and the first flagged round without the ground truth", () => {
    const round = recorded.rounds[0];
    const top = [...(round?.clients ?? [])].sort((a, b) => (b.score ?? 0) - (a.score ?? 0))[0];
    expect(round && highestScore(round)?.client_id).toBe(top?.client_id);
    expect(firstFlagged(session.rounds)?.round_id).toBe("round-001");
    expect(firstFlagged(small.rounds)).toBeUndefined();
    const few = small.rounds[0];
    expect(few && highestScore(few)).toBeUndefined();
  });
});
