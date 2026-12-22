import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import type { DeloraEvent } from "../../api/events";
import { body } from "../../test/fixtures";
import { latestLine, stepText } from "./jobText";

type LabJob = Schemas["LabJob"];
const recorded = body("lab-job") as LabJob;
const real: LabJob = { ...recorded, request: { ...recorded.request, mode: "real" } };

describe("stepText", () => {
  it("has words for every step the worker reports", () => {
    const steps = new Set(
      (body("events-lab-job") as DeloraEvent[])
        .filter((e) => e.type === "lab.job.progress")
        .map((e) => e.payload.step as string),
    );
    expect(steps.size).toBeGreaterThan(2);
    for (const step of steps) {
      const text = stepText({ ...recorded, step });
      expect(text).toMatch(/^[A-Z]/);
      expect(text).not.toBe(step);
    }
  });

  it("does not call generated vectors training", () => {
    expect(stepText({ ...real, step: "simulate" })).toBe("Training client updates");
    expect(stepText({ ...recorded, step: "simulate" })).toBe("Generating client updates");
  });

  it("shows a step it does not know as it is, and nothing before the first one", () => {
    expect(stepText({ ...recorded, step: "upload" })).toBe("upload");
    expect(stepText({ ...recorded, step: null })).toBeNull();
  });
});

describe("latestLine", () => {
  it("is the worker's last own line", () => {
    expect(latestLine(recorded.log_tail)).toBe(recorded.log_tail.at(-1));
  });

  it("skips what the training libraries print", () => {
    expect(
      latestLine([
        "loading DistilBERT, data and the global adapter",
        "trained 4/10 client updates",
        '{"level": "INFO", "msg": "client trained", "client_id": "client-04"}',
        "  warnings.warn(",
      ]),
    ).toBe("trained 4/10 client updates");
    expect(latestLine(["Loading weights: 100%"])).toBeNull();
    expect(latestLine([])).toBeNull();
  });
});
