/** The headline of every page's display: worked out from the data, and true in the odd cases too. */
import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import type { LiveNode, LiveRun } from "../api/live";
import { RUN } from "../test/run";
import { ledgerAnswer, type LedgerDetail } from "../components/chain/ledger";
import { ArrivalWall } from "../components/live/ArrivalWall";
import { liveAnswer } from "../components/live/liveText";
import { modelAnswer, type Lineage } from "../components/model/lineageText";
import { ArmLanes } from "../components/studio/ArmLanes";
import type { Tile } from "../components/studio/network";
import { body } from "../test/fixtures";
import { renderRoute, renderWithClient } from "../test/render";
import { attackAnswer } from "./AttacksPage";
import { gatesAnswer } from "./BenchmarksPage";
import { comparisonAnswer } from "./ComparisonPage";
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
    expect(attackAnswer(recorded, true)).toBe("7 of 8 attackers were stopped in this round");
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
  });

  it("says why there are no verdicts, once that is known", () => {
    const none = round({ clients: [] });
    expect(attackAnswer(none, true, "unscreened")).toBe("No firewall judged this round");
    expect(attackAnswer(none, true, "under-way")).toBe(
      "The firewall has not judged this round yet",
    );
    expect(attackAnswer(none, true, null)).toBe("This round has no verdicts");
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

describe("Model", () => {
  const lineage = (name: string) => body(name) as Lineage;

  it("says how many updates went into the model, or that none did", () => {
    expect(modelAnswer(lineage("lineage-studio"))).toBe("8 of 12 updates went into the new model");
    expect(modelAnswer(lineage("lineage"))).toBe("This round made no new model");
  });

  it("makes no claim about a firewall that did not run or did not count", () => {
    expect(modelAnswer(lineage("lineage-unscreened"))).toBe(
      "All 10 updates were merged without a firewall",
    );
    const studio = lineage("lineage-studio");
    const uncounted = { ...studio, steps: studio.steps.map((s) => ({ ...s, merged: null })) };
    expect(modelAnswer(uncounted)).toBe("The firewall chose the updates of this model");
  });

  it("counts who has trained while the round is under way", () => {
    const l = lineage("lineage-studio");
    expect(modelAnswer({ ...l, under_way: true, expected: 20, nodes: l.nodes.slice(0, 5) })).toBe(
      "5 of 20 nodes have trained",
    );
  });
});

describe("Comparison", () => {
  const { arms } = body("studio-comparison") as Schemas["Comparison"];
  const withMatrix = (over: Partial<Schemas["ComparisonArm"]["matrix"]>) => ({
    arms: arms.map((a) => ({ ...a, matrix: { ...a.matrix, ...over } })),
  });

  it("speaks for the arm with the firewall", () => {
    expect(comparisonAnswer({ arms })).toBe(
      "With the firewall, 0 of 40 malicious updates were merged",
    );
    expect(comparisonAnswer(withMatrix({ malicious_merged: 0, malicious_excluded: 0 }))).toBe(
      "With the firewall, 60 of 60 honest updates were merged",
    );
    expect(comparisonAnswer({ arms: arms.filter((a) => !a.arm.firewall) })).toBe(
      "No arm of this comparison runs the firewall",
    );
    const none = { malicious_merged: 0, malicious_excluded: 0, honest_merged: 0 };
    expect(comparisonAnswer(withMatrix({ ...none, honest_excluded: 0 }))).toBe(
      "The firewall arm has not finished a round yet",
    );
  });

  it("draws one heavy line, in that arm, and says every number in words", () => {
    renderWithClient(<ArmLanes arms={arms} />);
    expect(screen.getAllByTestId("arm-wall")).toHaveLength(1);
    expect(screen.getByRole("img")).toHaveAccessibleName(
      /malicious 40 merged, 0 kept out.*malicious 0 merged, 40 kept out; honest 60 merged, 0 kept out/,
    );
  });

  it.each([
    [1120, "beside"],
    [700, "above"],
    [310, "above"],
  ])("at %d px the name of an arm stands %s its bars", (width, place) => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(width);
    renderWithClient(<ArmLanes arms={arms} />);
    const name = screen.getByText("DeLoRA-Shield firewall + trimmed mean");
    const roles = screen.getAllByText("Malicious").map((t) => Number(t.getAttribute("y")));
    const y = Number(name.getAttribute("y"));
    const own = roles.at(-1) ?? 0;
    expect(place === "above" ? own - y : y - own).toBeGreaterThanOrEqual(
      place === "above" ? 18 : 0,
    );
    const wall = Number(screen.getByTestId("arm-wall").getAttribute("y1"));
    if (place === "above") expect(wall).toBeGreaterThan(y + 6);
    vi.restoreAllMocks();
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
    expect(networkAnswer([tile("a", null)], null, "running")).toBe(
      "1 node is waiting for the first round",
    );
    expect(networkAnswer([tile("a", true)], 0, "running")).toBe("The one update was merged");
    expect(networkAnswer([tile("a", null)], 0, "running")).toBe(
      "No node sent an update in this round",
    );
    expect(networkAnswer([tile("a", true), tile("b", false)], 0, "finished")).toBe(
      "1 of 2 updates stopped at the firewall",
    );
  });

  it("nobody waits in a session that ended before its first round", () => {
    const nodes = [tile("a", null), tile("b", null)];
    expect(networkAnswer(nodes, null, "stopped")).toBe(
      "This session was stopped before its first round",
    );
    expect(networkAnswer(nodes, null, "failed")).toBe("This session failed before its first round");
    expect(networkAnswer(nodes, null, "paused")).toBe("2 nodes are waiting for the first round");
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
    expect(run({ status: "failed" })).toBe("The model could not be prepared");
    expect(run({ status: "finished" })).toBe("The run has finished");
    expect(liveAnswer({ status: "finished" } as LiveRun, { allowed: 5, all: 8 })).toBe(
      "5 of 8 updates were merged in the last round",
    );
  });

  const node = (node_id: string, over: Partial<LiveNode> = {}) =>
    ({ node_id, last_seen_utc: null, revoked: false, sent: false, ...over }) as LiveNode;

  it("does not wait for a node whose key was withdrawn", () => {
    const nodes = [node("a"), node("b", { revoked: true }), node("c", { sent: true })];
    renderWithClient(<ArrivalWall nodes={nodes} verdicts={null} now={0} />);
    expect(screen.getByRole("region", { name: "Still to send: 1" })).toHaveTextContent("a");
    expect(screen.getByRole("region", { name: "Arrived: 1" })).toHaveTextContent("c");
    expect(screen.queryByText("b")).not.toBeInTheDocument();
  });

  it("says so when the firewall stopped nobody", () => {
    renderWithClient(
      <ArrivalWall nodes={[node("a")]} verdicts={new Map([["a", "ALLOW"]])} now={0} />,
    );
    expect(screen.getByText("No update was stopped in this round.")).toBeInTheDocument();
  });
});

describe("Chain", () => {
  const slashed = body("chain-round-slashed") as LedgerDetail;

  it("adds stakes that arrive as decimal text", () => {
    const parts = { burned: "200.000000000000000002", redistributed: "199.999999999999999998" };
    expect(ledgerAnswer({ ...slashed, ...parts })).toBe("Round 3 closed, 4 clients lost 400 DLORA");
    const one = { ...slashed, slashed: 1, burned: "50", redistributed: "50" };
    expect(ledgerAnswer(one, [{ client_id: "client-04", state: "slashed" }])).toBe(
      "Round 3 closed, client-04 lost 100 DLORA",
    );
  });

  it("says so when nobody lost anything", () => {
    expect(ledgerAnswer(body("chain-round-missing") as LedgerDetail)).toBe(
      "Round 2 closed without a slash",
    );
    expect(ledgerAnswer(body("chain-round-open") as LedgerDetail)).toBe("Round 9: reported");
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
