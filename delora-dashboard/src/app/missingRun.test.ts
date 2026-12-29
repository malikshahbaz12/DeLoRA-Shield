import { describe, expect, it } from "vitest";

import { ApiError } from "../api/client";
import { missingRun, type RunLook } from "./missingRun";

const error = (status: number, slug = "x") =>
  new ApiError({
    status,
    type: `urn:delora-shield:problem:${slug}`,
    title: "T",
    detail: "D",
    requestId: "r",
    instance: null,
  });
const some = { data: { items: [{}] }, error: null };
const empty = { data: { items: [] }, error: null };
const pending = { data: undefined, error: null };
const refused = (status: number) => ({ data: undefined, error: error(status) });
const look = (part: Partial<RunLook>): RunLook => ({
  exp: "e2",
  round: "round-000",
  runs: some,
  rounds: some,
  asked: null,
  ...part,
});

describe("what is missing for a page about a run", () => {
  it("nothing, when the round is there or still on its way", () => {
    expect(missingRun(look({}))).toBeNull();
    expect(missingRun(look({ rounds: pending, round: null }))).toBeNull();
    expect(missingRun(look({ exp: null, round: null, runs: pending, rounds: pending }))).toBeNull();
  });

  it("nothing, when only a list failed: the address names the run and the round", () => {
    expect(missingRun(look({ runs: refused(500) }))).toBeNull();
    expect(missingRun(look({ rounds: refused(500) }))).toBeNull();
  });

  it("everything, on a new installation, also when an old link names a run", () => {
    expect(missingRun(look({ exp: null, round: null, runs: empty, rounds: pending }))).toEqual({
      kind: "none",
    });
    expect(missingRun(look({ round: null, runs: empty, rounds: refused(404) }))).toEqual({
      kind: "none",
    });
  });

  it("a verdict: there are runs, but none was judged, so none was chosen", () => {
    expect(missingRun(look({ exp: null, round: null, rounds: pending }))).toEqual({
      kind: "unjudged",
    });
  });

  it("an answer: a list failed, and the address does not name what it would have given", () => {
    expect(
      missingRun(look({ exp: null, round: null, runs: refused(503), rounds: pending })),
    ).toMatchObject({ kind: "failed", error: { status: 503 } });
    expect(missingRun(look({ round: null, rounds: refused(500) }))).toMatchObject({
      kind: "failed",
      error: { status: 500 },
    });
  });

  it("the run: the API does not know it", () => {
    expect(missingRun(look({ rounds: refused(404) }))).toEqual({ kind: "unknown", run: "e2" });
  });

  it("the first round: of a run, a Studio session or a live run", () => {
    expect(missingRun(look({ round: null, rounds: empty }))).toEqual({
      kind: "no-rounds",
      run: "e2",
    });
    for (const rounds of [empty, refused(404)]) {
      expect(missingRun(look({ exp: "studio--abc", round: null, rounds }))).toEqual({
        kind: "session",
        id: "abc",
        run: "studio--abc",
      });
      expect(missingRun(look({ exp: "live--def", round: null, rounds }))).toEqual({
        kind: "live",
        id: "def",
        run: "live--def",
      });
    }
  });

  it("the round: the run has others", () => {
    const unknown = error(404, "unknown-round");
    expect(missingRun(look({ round: "round-900", asked: unknown }))).toEqual({
      kind: "unknown-round",
      run: "e2",
      round: "round-900",
    });
    // Another fault of the round is said where the round would be.
    expect(missingRun(look({ asked: error(500) }))).toBeNull();
    expect(missingRun(look({ asked: error(404, "round-result-missing") }))).toBeNull();
  });

  it("nothing, when a refresh failed and the last answer is still there", () => {
    expect(missingRun(look({ rounds: { data: some.data, error: error(500) } }))).toBeNull();
    expect(missingRun(look({ rounds: { data: some.data, error: error(404) } }))).toBeNull();
  });
});
