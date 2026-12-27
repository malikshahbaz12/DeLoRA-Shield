import { describe, expect, it } from "vitest";

import { shareBase } from "./scree";

/** Baseline of 12 px text: the letters stand on it and reach about 10 px up and 3 px down. */
const crosses = (base: number, line: number) => line > base - 11 && line < base + 4;

describe("the words above the first bar", () => {
  it("stand right above the bar", () => {
    expect(shareBase(100, null)).toBe(92);
    expect(shareBase(100, 40)).toBe(92);
    expect(shareBase(40, 100)).toBe(32); // the bar is taller than the firewall's line
  });

  it("are never crossed by the firewall's line, wherever the two stand", () => {
    for (let bar = 28; bar <= 200; bar++)
      for (let line = 28; line <= 200; line++) {
        const base = shareBase(bar, line);
        expect(crosses(base, line), `bar ${String(bar)}, line ${String(line)}`).toBe(false);
        expect(base).toBeGreaterThanOrEqual(12);
        expect(base).toBeLessThan(bar);
      }
  });
});
