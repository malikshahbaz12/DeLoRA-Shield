import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { body } from "../test/fixtures";
import { findRuns, groupRuns, runRows } from "./runSearch";

type Run = Schemas["ExperimentSummary"];
const recorded = (body("experiments") as Schemas["ExperimentList"]).items;
const [first] = recorded;
if (first === undefined) throw new Error("no recorded run");

const run = (experiment: string, variant: string, more: Partial<Run> = {}): Run => ({
  ...first,
  id: `${experiment}--${variant.replaceAll(".", "_")}`,
  experiment,
  variant,
  lab: false,
  lab_mode: null,
  last_run_utc: "2026-12-10T16:39:27Z",
  ...more,
});
const RUNS = [
  run("e2_detection", "backdoor-r0.2-a0.5-s0"),
  run("e2_detection", "backdoor-r0.4-a0.5-s0"),
  run("e2_detection", "backdoor-r0.4-a0.5-s1"),
  run("e3_noniid", "backdoor-r0.4-a0.1-s0"),
  run("p2_03_heldout", "sign_flip-r0.4-a0.5-s3", { last_run_utc: "2026-12-17T09:00:00Z" }),
  run("p2_03_heldout", "sign_flip-r0.4-a0.5-s10", { last_run_utc: "2026-12-17T10:00:00Z" }),
  run("lab", "20261221-091500-real-s0", {
    lab: true,
    lab_mode: "real",
    last_run_utc: "2026-12-21T09:20:00Z",
  }),
  run("studio", "4eaf3c4221a64e0f", {
    lab: true,
    lab_mode: "synthetic",
    last_run_utc: "2026-12-23T08:00:00Z",
  }),
  run("studio", "099b18b4393240b3", {
    lab: true,
    lab_mode: "synthetic",
    last_run_utc: "2026-12-22T08:00:00Z",
  }),
];
const rows = runRows(RUNS, new Map([["studio--4eaf3c4221a64e0f", "Late-joining ring"]]));
const ids = (query: string) => findRuns(rows, query).map((r) => r.run.id);

describe("finding a run by its words", () => {
  it("finds one run from its settings, in any order", () => {
    const wanted = "e2_detection--backdoor-r0_4-a0_5-s0";
    expect(ids("backdoor 40 alpha 0.5 seed 0")).toEqual([wanted]);
    expect(ids("seed 0, 0.5, 40% e2")).toEqual([wanted]);
    expect(ids("e2 r0.4 s0")).toEqual([wanted]);
    expect(ids("α 0.5 backdoor 40 seed 0")).toEqual([wanted]);
  });

  it("takes the number after seed for the seed, and not for a day or a share", () => {
    expect(ids("seed 3")).toEqual(["p2_03_heldout--sign_flip-r0_4-a0_5-s3"]);
    expect(ids("seed 1")[0]).toBe("e2_detection--backdoor-r0_4-a0_5-s1");
  });

  it("finds a run by its id, whole or in part, and by the name of its session", () => {
    expect(ids("e2_detection--backdoor-r0_4-a0_5-s0")).toEqual([
      "e2_detection--backdoor-r0_4-a0_5-s0",
    ]);
    expect(ids("4eaf")).toEqual(["studio--4eaf3c4221a64e0f"]);
    expect(ids("late ring")).toEqual(["studio--4eaf3c4221a64e0f"]);
  });

  it("finds runs by how they were made and by their day", () => {
    expect(ids("quick real")).toEqual(["lab--20261221-091500-real-s0"]);
    expect(ids("2026-12-17")).toHaveLength(2);
  });

  it("puts the better match first: a whole word before a beginning, the name before the rest", () => {
    const found = ids("flip 10");
    expect(found[0]).toBe("p2_03_heldout--sign_flip-r0_4-a0_5-s10");
  });

  it("wants every word, and says so with an empty list", () => {
    expect(ids("backdoor 60")).toEqual([]);
    expect(ids("")).toHaveLength(RUNS.length);
    expect(ids("  ")).toHaveLength(RUNS.length);
  });
});

describe("runs by experiment", () => {
  it("puts the experiment with the newest run first, and counts its runs", () => {
    expect(groupRuns(findRuns(rows, "")).map((g) => [g.group, g.rows.length])).toEqual([
      ["Studio sessions", 2],
      ["Quick runs", 1],
      ["p2_03_heldout", 2],
      ["e2_detection", 3],
      ["e3_noniid", 1],
    ]);
  });

  it("orders the runs of an experiment by their settings, and sessions by their time", () => {
    const groups = groupRuns(findRuns(rows, ""));
    expect(groups[2]?.rows.map((r) => r.name.seed)).toEqual([3, 10]);
    expect(groups[3]?.rows.map((r) => [r.name.attackers, r.name.seed])).toEqual([
      [0.2, 0],
      [0.4, 0],
      [0.4, 1],
    ]);
    expect(groups[0]?.rows.map((r) => r.name.what)).toEqual([
      "Late-joining ring",
      "Session 099b18b4",
    ]);
  });

  it("while searching, puts the experiment with the best match first", () => {
    const groups = groupRuns(findRuns(rows, "backdoor 0.1"));
    expect(groups.map((g) => g.group)).toEqual(["e3_noniid"]);
    expect(groupRuns(findRuns(rows, "sign flip seed 10"))[0]?.group).toBe("p2_03_heldout");
  });

  it("knows every recorded run and finds each one by its own id", () => {
    const all = runRows(recorded, new Map());
    expect(all).toHaveLength(recorded.length);
    for (const e of recorded) expect(findRuns(all, e.id)[0]?.run.id).toBe(e.id);
  });
});
