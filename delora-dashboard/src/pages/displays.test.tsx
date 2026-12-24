/** The headline of every page's display: worked out from the data, and true in the odd cases too. */
import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import type { LiveRun } from "../api/live";
import { RUN } from "../app/router.test";
import { ledgerAnswer, type LedgerDetail } from "../components/chain/ledger";
import { liveAnswer } from "../components/live/liveText";
import type { Tile } from "../components/studio/network";
import { body } from "../test/fixtures";
import { renderRoute } from "../test/render";
import { attackAnswer } from "./AttacksPage";
import { gatesAnswer } from "./BenchmarksPage";
import { roundAnswer } from "./OverviewPage";
import { policyAnswer } from "./PolicyPage";
import { spectralAnswer } from "./SpectralPage";
import { networkAnswer } from "./StudioSessionPage";

type AttackRound = Schemas["AttackRound"];
const recorded = (body("attacks") as Schemas["RunAttacks"]).rounds[0];
if (recorded === undefined) throw new Error("the recorded run has no round");

describe("Overview", () => {
  it.each([
    [{ ALLOW: 13, QUARANTINE: 7 }, 20, "7 of 20 updates stopped at the firewall"],
    [{ ALLOW: 20 }, 20, "All 20 updates passed the firewall"],
    [{ ALLOW: 1 }, 1, "The one update passed the firewall"],
    [{}, 0, "No client sent an update in this round"],
  ])("%o of %i", (verdict_counts, n_clients, says) => {
    expect(roundAnswer({ n_clients, verdict_counts: verdict_counts })).toBe(says);
  });
});

describe("Spectral", () => {
  it("names the share of the largest eigenvalue, or that there is no spectrum", () => {
    expect(spectralAnswer({ eigenvalues: [3, 1] })).toBe("One direction holds 75.0% of this round");
    expect(spectralAnswer({ eigenvalues: null })).toBe("No spectrum was recorded for this round");
  });
});

describe("Attack monitor", () => {
  const cell = (id: string, over: Partial<Schemas["AttackCell"]>): Schemas["AttackCell"] => ({
    actual: "honest",
    attacking: false,
    attribution: null,
    attribution_outcome: null,
    client_id: id,
    score: 0.1,
    verdict: "ALLOW",
    ...over,
  });
  const round = (over: Partial<AttackRound>): AttackRound => ({ ...recorded, ...over });
  const attacker = { actual: "backdoor", attacking: true, verdict: "QUARANTINE" } as const;

  it("says how many attackers were stopped", () => {
    const clients = [cell("a", attacker), cell("b", {})];
    expect(attackAnswer(round({ clients, recall: 1 }), true)).toBe(
      "Every attacker was stopped in this round",
    );
    expect(attackAnswer(round({ clients, recall: 0 }), true)).toBe(
      "No attacker was stopped in this round",
    );
  });

  it("does not speak of a failed defence before a sleeper ring wakes", () => {
    const clients = [cell("a", { actual: "backdoor" }), cell("b", {})];
    expect(attackAnswer(round({ clients, recall: 0 }), true)).toBe(
      "No attacker is active in this round yet",
    );
  });

  it("never tells of attackers while the ground truth is hidden", () => {
    const clients = [cell("a", attacker), cell("b", {})];
    expect(attackAnswer(round({ clients, recall: 1 }), false)).toBe(
      "1 of 2 updates stopped in this round",
    );
    expect(attackAnswer(round({ clients: [] }), true)).toBe("No firewall judged this round");
  });
});

describe("Benchmarks and Policy", () => {
  it("count the targets that were met", () => {
    expect(gatesAnswer({ pass: 5, missed: 1, not_measured: 1 }, 7)).toBe("5 of 7 targets met");
    expect(gatesAnswer({ pass: 0, missed: 0, not_measured: 7 }, 7)).toBe(
      "No target has been measured yet",
    );
  });

  it("say what the policy does with a high score", () => {
    const policy = body("policy-0.3.0") as Schemas["PolicyDetail"];
    expect(policyAnswer(policy)).toBe("A score above 0.285 is quarantined");
    expect(policyAnswer({ ...policy, can_quarantine: false })).toBe(
      "This policy measures and quarantines nobody",
    );
  });
});

describe("Studio session", () => {
  const tile = (id: string, merged: boolean | null): Tile => ({
    nodeId: id,
    role: "honest",
    group: merged === null ? "waiting" : merged ? "ALLOW" : "QUARANTINE",
    result: merged === null ? null : ({ merged } as Tile["result"]),
    history: [],
  });

  it("keeps the grammar for one node, and counts what was stopped", () => {
    expect(networkAnswer([tile("a", null)], null)).toBe("1 node is waiting for the first round");
    expect(networkAnswer([tile("a", true)], 0)).toBe("The one update was merged");
    expect(networkAnswer([tile("a", null)], 0)).toBe("No node sent an update in this round");
    expect(networkAnswer([tile("a", true), tile("b", false)], 0)).toBe(
      "1 of 2 updates stopped at the firewall",
    );
  });
});

describe("Live nodes", () => {
  const run = (over: Partial<LiveRun>) =>
    liveAnswer({ status: "open", nodes: 5, sent: 0, ...over } as LiveRun);

  it("says what the run waits for", () => {
    expect(run({ nodes: 0 })).toBe("The run is waiting for its first node");
    expect(run({})).toBe("No node has sent its update yet");
    expect(run({ sent: 3 })).toBe("3 of 5 nodes have sent their update");
    expect(run({ status: "judging", sent: 5 })).toBe("The firewall is judging 5 updates");
  });
});

describe("Chain", () => {
  const slashed = body("chain-round-slashed") as LedgerDetail;

  it("adds stakes that arrive as decimal text", () => {
    const parts = { burned: "200.000000000000000002", redistributed: "199.999999999999999998" };
    expect(ledgerAnswer({ ...slashed, ...parts })).toMatch(/closed, 4 clients lost 400\b/);
  });

  it("says so when nobody lost anything", () => {
    expect(ledgerAnswer(body("chain-round-missing") as LedgerDetail)).toMatch(
      /closed without a slash$/,
    );
  });
});

describe("one display per page", () => {
  it.each([
    ["/", 1],
    ["/spectral", 1],
    ["/model", 1],
    ["/attacks", 1],
    ["/benchmarks", 1],
    ["/policy", 1],
    ["/clients", 0],
    ["/audit", 0],
  ])("%s has %i", async (path, count) => {
    renderRoute(path + RUN);
    await screen.findByRole("heading", { level: 1 });
    await waitFor(() => {
      expect(document.querySelectorAll("[data-display]")).toHaveLength(count);
    });
  });
});
