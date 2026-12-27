import { describe, expect, it } from "vitest";

import type { LiveNode, LiveRun } from "../../api/live";
import { commands, judgedRound, nodeState, shownRound, standing } from "./liveText";

const run = (over: Partial<LiveRun>): LiveRun => ({
  id: "a1",
  name: "Three laptops",
  model: "distilbert",
  status: "open",
  experiment_id: "live--a1",
  rounds: 3,
  current_round: 1,
  min_nodes: 4,
  close_when_all_sent: true,
  nodes: 4,
  sent: 2,
  policy_version: "0.3.0",
  detects: true,
  own_wallets: false,
  chain: null,
  error: null,
  created_utc: "2026-12-24T08:00:00Z",
  updated_utc: "2026-12-24T08:00:00Z",
  ...over,
});

const node = (over: Partial<LiveNode>): LiveNode => ({
  node_id: "laptop-1",
  created_utc: "2026-12-24T08:00:00Z",
  last_seen_utc: null,
  revoked: false,
  sent: false,
  received_utc: null,
  n_samples: null,
  train_seconds: null,
  update_sha256: null,
  rounds_sent: 0,
  wallet: null,
  ...over,
});

describe("a live run in words", () => {
  it("shows the open round, and the last judged one once the run is over", () => {
    expect(shownRound(run({}))).toBe("round-001");
    expect(judgedRound(run({}))).toBe("round-000");
    expect(shownRound(run({ status: "finished", current_round: 3 }))).toBe("round-002");
    expect(judgedRound(run({ current_round: 0 }))).toBeNull();
  });

  it("counts one round in the singular", () => {
    expect(standing(run({ status: "finished", rounds: 1 }))).toBe("The round is judged.");
    expect(standing(run({ status: "finished" }))).toBe("All 3 rounds are judged.");
  });

  it("says what a round of nodes with their own wallets waits for", () => {
    const chain = {
      chain_id: 31337,
      coordinator: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
      minimum_stake: "100",
      number: null,
      commit_deadline_utc: null,
      reveal_deadline_utc: null,
      ready: 1,
      committed: 0,
      revealed: 0,
    };
    const own = run({ own_wallets: true, chain });
    expect(standing(own)).toContain("4 nodes have paid in the stake of 100 DLORA; 1 has.");
    const open = run({
      own_wallets: true,
      chain: { ...chain, number: 7, committed: 4, revealed: 3 },
    });
    expect(standing(open)).toContain("4 nodes have committed on the chain and 3 revealed.");
    const start = commands("unix", "https://s", "k", chain.coordinator)[1];
    expect(start).toContain(`--coordinator ${chain.coordinator}`);
    expect(commands("unix", "https://s", "k")[1]).not.toContain("wallet");
  });

  it("calls a node silent only after 15 minutes", () => {
    const seen = node({ last_seen_utc: "2026-12-24T08:00:00Z" });
    const at = Date.parse("2026-12-24T08:00:00Z");
    expect(nodeState(node({}), at)).toBe("never");
    expect(nodeState(seen, at + 15 * 60_000)).toBe("training");
    expect(nodeState(seen, at + 15 * 60_000 + 1)).toBe("silent");
    expect(nodeState({ ...seen, sent: true }, at + 60 * 60_000)).toBe("sent");
  });
});
