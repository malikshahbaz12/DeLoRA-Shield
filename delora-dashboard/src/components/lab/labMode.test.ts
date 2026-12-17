/**
 * Real LoRA training is the default mode (decision 2026-12-17); synthetic is a fast preview used
 * by default only where this host cannot train the configured model. Capabilities are the real
 * API's answer (fixture capabilities, recorded on this laptop: distilbert, trainable on CPU).
 */
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { defaultMode, LAB_DEFAULTS, labOptions } from "./labForm";

const caps = body("capabilities") as Schemas["Capabilities"];

describe("default mode", () => {
  it("is real when the host can train the configured model", () => {
    expect(caps.lab.real_available).toBe(true);
    expect(defaultMode(caps)).toBe("real");
    expect(labOptions(caps).defaultMode).toBe("real");
    expect(labOptions(caps).realModel).toBe(caps.lab.real_model);
    expect(LAB_DEFAULTS.mode).toBe("real");
  });

  it("falls back to the synthetic preview only where real training cannot run", () => {
    const gpuOnly = { ...caps, lab: { ...caps.lab, real_available: false } };
    expect(defaultMode(gpuOnly)).toBe("synthetic");
  });

  it("is real before capabilities load (the API refuses clearly if it cannot run)", () => {
    expect(defaultMode(undefined)).toBe("real");
  });
});
