import { describe, expect, it } from "vitest";

import { contradicts } from "./askAgain";

const listed = (round_id: string, result_available: boolean) => ({ round_id, result_available });
const judged = [listed("round-000", true), listed("round-001", false)];

describe("an answer that the list of rounds contradicts", () => {
  it.each([
    ["the run is not there", "unknown-experiment", null, true],
    ["the round is not there", "unknown-round", "round-001", true],
    ["the round is not there, and the list does not name it", "unknown-round", "round-900", false],
    ["the round has no verdicts", "round-result-missing", "round-000", true],
    ["the round has no verdicts, and the list agrees", "round-result-missing", "round-001", false],
    ["the run has no audit log", "audit-missing", null, true],
    ["something else is wrong", "unreadable-artifact", "round-000", false],
  ])("%s", (_, slug, round, expected) => {
    expect(contradicts(judged, slug, round)).toBe(expected);
  });

  it("is none before the first round, nor before the first verdict", () => {
    expect(contradicts([], "unknown-experiment", null)).toBe(false);
    expect(contradicts([listed("round-000", false)], "audit-missing", null)).toBe(false);
  });
});
