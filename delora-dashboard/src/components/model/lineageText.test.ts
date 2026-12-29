import { describe, expect, it } from "vitest";

import { body } from "../../test/fixtures";
import {
  madeSentence,
  mergedText,
  modelAnswer,
  modelLede,
  notJudged,
  trainedText,
  whyNoVerdicts,
  type Lineage,
} from "./lineageText";

const recorded = (name: string) => body(name) as Lineage;
const stopped = recorded("lineage-abandoned");
const live = recorded("lineage-under-way");
const unscreened = recorded("lineage-unscreened");
const judged = recorded("lineage-studio");
/** The firewall let one of ten updates through, too few for a robust merge. */
const nothing = recorded("lineage-nothing-merged");
/** A Studio round whose nodes still train. */
const training = { ...stopped, abandoned: false, under_way: true };

describe("why a round has no verdicts", () => {
  it("knows the three reasons, and none for a round that was judged", () => {
    expect([training, stopped, unscreened, judged, nothing].map(whyNoVerdicts)).toEqual([
      "under-way",
      "abandoned",
      "unscreened",
      null,
      null,
    ]);
  });

  it("says each in its own words, of the round and of the run", () => {
    expect(notJudged("under-way", "round")).toBe("The firewall has not judged this round yet");
    expect(notJudged("abandoned", "run")).toBe("This run ended before the firewall judged it");
    expect(notJudged("unscreened", "round")).toBe("No firewall judged this round");
    expect(notJudged(null, "round")).toBe("This round has no verdicts");
  });

  it("says how far the nodes came, in the present or in the past", () => {
    expect(trainedText(training)).toBe("9 of 20 nodes have trained");
    expect(trainedText(stopped)).toBe("9 of 20 nodes had trained");
    expect(trainedText({ ...stopped, expected: null })).toBe("9 nodes had trained");
    expect(trainedText({ ...training, expected: null })).toBe("9 nodes have trained so far");
    const nobody = { nodes: [], expected: null };
    expect(trainedText({ ...training, ...nobody })).toBe("No node has trained yet");
    expect(trainedText({ ...stopped, ...nobody })).toBe("No node had trained");
  });

  it("knows of a live node only that its update has come", () => {
    expect(trainedText(live)).toBe("0 of 25 nodes have sent an update");
    expect(madeSentence(live)).toBe(
      "This round is under way. 0 of 25 nodes have sent an update. The firewall judges the updates when the round is closed.",
    );
  });

  it("tells a reader what comes next, or that nothing comes any more", () => {
    expect(madeSentence(training)).toBe(
      "This round is under way. 9 of 20 nodes have trained. The firewall judges the updates when all of them are in.",
    );
    expect(madeSentence({ ...training, expected: training.nodes.length })).toBe(
      "This round is under way. 9 of 9 nodes have trained. The firewall is judging the updates.",
    );
    expect(madeSentence(stopped)).toBe(
      "This round ended before the firewall judged it. 9 of 20 nodes had trained.",
    );
    expect(madeSentence(unscreened)).toBe(
      "No firewall judged this round: all 10 updates were merged, whatever they held.",
    );
  });
});

describe("the display of a round's model", () => {
  it("speaks of a stopped round in the past", () => {
    expect(modelAnswer(stopped)).toBe("This round ended before the firewall judged it");
    expect(modelLede(stopped)).toBe("9 of 20 nodes had trained.");
  });

  it("says why a round merged nothing, and does not look for a file", () => {
    expect(modelAnswer(nothing)).toBe("This round made no new model");
    expect(modelLede(nothing)).toBe(
      "The firewall judged 10 updates and merged none of them: a robust merge needs 3 allowed updates.",
    );
    // The record of a Studio session names the way of merging also when nobody was allowed.
    const plain = {
      ...nothing,
      steps: nothing.steps.map((s) => ({ ...s, method: "trimmed_mean (engine aggregator)" })),
    };
    expect(modelLede(plain)).toBe("The firewall judged 10 updates and merged none of them.");
  });
});

describe("the list of model versions", () => {
  it("calls a round judged only when it was judged", () => {
    const [only] = recorded("lineage").steps;
    const [never] = stopped.steps;
    if (only === undefined || never === undefined) throw new Error("no step was recorded");
    expect([only.merge, never.merge]).toEqual(["none", "none"]);
    expect(mergedText(only)).toBe("judged only");
    expect(mergedText(never)).toBe("no verdicts");
    const [none] = nothing.steps;
    expect(none && mergedText(none)).toBe("none merged");
  });
});
