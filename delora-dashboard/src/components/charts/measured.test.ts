/** A round whose policy only measures: `threshold` is null and `measured_only` names the score. */
import { describe, expect, it } from "vitest";

import type { ClientRow, Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { traceSentence } from "./RoundTrace";
import { screeCaption, screeNote } from "./scree";
import { clientThreshold, leadScore, statisticFor, traceData } from "./statistic";

const { result } = body("round") as Schemas["RoundDetail"];
const clients = (body("clients") as { items: ClientRow[] }).items;
const measured: Schemas["RoundResult"] = {
  ...result,
  threshold: null,
  measured_only: "projected_peer",
  policy_version: "0.6.0",
};
/** The same without the field: a round of an engine that did not write it. */
const bare: Schemas["RoundResult"] = { ...result, threshold: null, policy_version: "0.6.0" };

describe("a round that was only measured", () => {
  it("is drawn by the score its policy measures", () => {
    expect(statisticFor(measured, clients)).toEqual({ key: "projected_peer", perClient: true });
    expect(statisticFor(bare, clients)).toEqual({ key: "spectral", perClient: false });
  });

  it("has no threshold to stand above or below", () => {
    expect(clientThreshold(measured, clients)).toBeNull();
    const lead = leadScore({ result: measured, clients });
    const highest = Math.max(
      ...clients.map((c) => (c.scores as Record<string, number>).projected_peer ?? 0),
    );
    expect(lead).toEqual({ key: "projected_peer", threshold: null, max: highest });
  });

  it("says why there is no line, in the words of the figure", () => {
    const why = "Policy 0.6.0 only measures: it sets no threshold.";
    expect(traceSentence(traceData(clients, "projected_peer"), measured, true)).toBe(why);
    expect(screeNote(measured)).toBe(why);
    expect(screeCaption(measured)).toContain(why);
    expect(screeNote(bare)).toBe("No threshold recorded.");
  });
});
