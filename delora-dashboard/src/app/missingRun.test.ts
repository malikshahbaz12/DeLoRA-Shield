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
const listed = (round_id: string, result_available = true) => ({ round_id, result_available });
const some = { data: { items: [listed("round-000")] }, error: null };
const empty = { data: { items: [] }, error: null };
const pending = { data: undefined, error: null };
const refused = (status: number) => ({ data: undefined, error: error(status) });
const look = (part: Partial<RunLook>): RunLook => ({
  exp: "e2",
  round: "round-000",
  runs: some,
  rounds: some,
  asked: null,
  outdated: false,
  verdicts: false,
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
    expect(missingRun(look({ asked: error(500), verdicts: true }))).toBeNull();
  });

  it("the verdicts, on a page that shows them: the list of rounds knows it first", () => {
    const rounds = {
      data: { items: [listed("round-000"), listed("round-001", false)] },
      error: null,
    };
    const none = { kind: "no-verdicts", of: "round", run: "e2", round: "round-001" };
    expect(missingRun(look({ rounds, round: "round-001", verdicts: true }))).toEqual(none);
    expect(missingRun(look({ rounds, round: "round-000", verdicts: true }))).toBeNull();
    // How a round's model was made can be shown without them.
    expect(missingRun(look({ rounds, round: "round-001" }))).toBeNull();
    // Without the list the round's own answer says it.
    const asked = error(404, "round-result-missing");
    for (const unknown of [pending, refused(500)])
      expect(
        missingRun(look({ rounds: unknown, round: "round-001", verdicts: true, asked })),
      ).toEqual(none);
  });

  it("the audit log: no round of the run was judged, and the newest one says why", () => {
    const rounds = { data: { items: [listed("round-000"), listed("round-001")] }, error: null };
    const asked = error(404, "audit-missing");
    const none = { kind: "no-verdicts", of: "run", run: "e2" };
    expect(missingRun(look({ rounds, asked }))).toEqual({ ...none, round: "round-001" });
    expect(missingRun(look({ rounds: pending, asked }))).toEqual({ ...none, round: null });
    expect(missingRun(look({ round: null, rounds: empty, asked }))).toEqual({
      kind: "no-rounds",
      run: "e2",
    });
    expect(missingRun(look({ rounds: refused(404), asked }))).toEqual({
      kind: "unknown",
      run: "e2",
    });
  });

  it("only the answer, when it was asked for before the run was written", () => {
    const asked = error(404, "unknown-experiment");
    // The list of rounds has the last word on what there is, and it is on its way.
    expect(missingRun(look({ rounds: pending, round: null, asked }))).toEqual({ kind: "reading" });
    // It names the run by now, so the old answer is asked for again.
    expect(missingRun(look({ asked, outdated: true }))).toEqual({ kind: "reading" });
    // Asked again, and still "not there": the page shows the fault with its Retry.
    expect(missingRun(look({ asked }))).toBeNull();
  });

  it("only the answer, when the round has been judged since, and not the verdicts", () => {
    const asked = error(404, "audit-missing");
    expect(missingRun(look({ asked, outdated: true }))).toEqual({ kind: "reading" });
    const waits = { data: { items: [listed("round-000", false)] }, error: null };
    expect(missingRun(look({ rounds: waits, asked, outdated: true, verdicts: true }))).toEqual({
      kind: "no-verdicts",
      of: "round",
      run: "e2",
      round: "round-000",
    });
  });

  it("nothing, when a refresh failed and the last answer is still there", () => {
    expect(missingRun(look({ rounds: { data: some.data, error: error(500) } }))).toBeNull();
    expect(missingRun(look({ rounds: { data: some.data, error: error(404) } }))).toBeNull();
  });
});
