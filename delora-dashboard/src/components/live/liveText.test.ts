import { describe, expect, it } from "vitest";

import type { LiveNode, LiveRun } from "../../api/live";
import { judgedRound, nodeState, shownRound, standing } from "./liveText";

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

  it("calls a node silent only after 15 minutes", () => {
    const seen = node({ last_seen_utc: "2026-12-24T08:00:00Z" });
    const at = Date.parse("2026-12-24T08:00:00Z");
    expect(nodeState(node({}), at)).toBe("never");
    expect(nodeState(seen, at + 15 * 60_000)).toBe("training");
    expect(nodeState(seen, at + 15 * 60_000 + 1)).toBe("silent");
    expect(nodeState({ ...seen, sent: true }, at + 60 * 60_000)).toBe("sent");
  });
});
