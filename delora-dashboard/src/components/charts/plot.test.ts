import { describe, expect, it } from "vitest";

import { formatNumber } from "../../lib/format";
import {
  axisFor,
  fittingLabels,
  linear,
  logarithmic,
  logAxisFor,
  niceStep,
  shortNames,
  spreadLabels,
  standsClear,
} from "./plot";

describe("niceStep", () => {
  it.each([
    [1, 4, 0.5],
    [0.4, 4, 0.1],
    [20, 4, 5],
    [7, 4, 2],
    [2.8, 3, 1],
    [1000, 5, 200],
  ])("divides %d into about %d parts at %d", (span, count, step) => {
    expect(niceStep(span, count)).toBeCloseTo(step, 12);
  });

  it("has an answer when there is nothing to divide", () => {
    expect(niceStep(0, 4)).toBe(1);
    expect(niceStep(Number.NaN, 4)).toBe(1);
  });
});

describe("axisFor", () => {
  it("starts at zero, leaves room above the highest value and ticks at round numbers", () => {
    const axis = axisFor([0.08, 0.401]);
    expect(axis.min).toBe(0);
    expect(axis.max).toBeGreaterThan(0.401);
    expect(axis.ticks).toEqual([0, 0.2, 0.4]);
  });

  it("always contains the values it is told to include, e.g. a threshold", () => {
    const axis = axisFor([0.01, 0.02], { include: [0, 0.285] });
    expect(axis.max).toBeGreaterThan(0.285);
  });

  it("reaches below zero only when a value does", () => {
    const axis = axisFor([-1.2, 0.6]);
    expect(axis.min).toBeLessThan(-1.2);
    expect(axis.ticks).toContain(0);
    expect(axisFor([0.2]).min).toBe(0);
  });

  it("uses a fixed domain as it is", () => {
    expect(axisFor([0.3], { domain: [0, 1] })).toMatchObject({ min: 0, max: 1 });
  });

  it.each([[[]], [[0]], [[0, 0, 0]], [[Number.NaN]]])(
    "still is an axis for values without a span (%j)",
    (values) => {
      const axis = axisFor(values);
      expect(axis.max).toBeGreaterThan(axis.min);
      expect(axis.ticks.length).toBeGreaterThan(0);
    },
  );

  it.each([[[0.0004, 0.0011]], [[0.05, 0.21]], [[3, 9]], [[120, 4300]], [[0.94, 1.02]]])(
    "prints every tick of %j differently, inside the axis",
    (values) => {
      const { ticks, decimals, min, max } = axisFor(values);
      const printed = ticks.map((t) => formatNumber(t, decimals));
      expect(new Set(printed).size).toBe(ticks.length);
      expect(ticks.every((t) => t >= min && t <= max)).toBe(true);
      printed.forEach((p, i) => {
        expect(Number(p)).toBeCloseTo(ticks[i] ?? 0, 12);
      });
    },
  );
});

describe("logAxisFor", () => {
  it("ticks at 1, 2 and 5 times powers of ten", () => {
    expect(logAxisFor([3, 40]).ticks).toEqual([1, 2, 5, 10, 20, 50]);
  });

  it("keeps only the powers of ten over a long range", () => {
    expect(logAxisFor([0.02, 90]).ticks).toEqual([0.01, 0.1, 1, 10, 100]);
  });

  it("leaves out what a logarithm cannot show", () => {
    expect(logAxisFor([0, -3])).toMatchObject({ min: 1, max: 10 });
    expect(logAxisFor([0, 4]).min).toBe(1);
  });
});

describe("positions", () => {
  it("puts the ends of the axis at the given pixels, either way round", () => {
    const axis = { min: 1, max: 100 };
    for (const scale of [linear(axis, 200, 20), logarithmic(axis, 200, 20)]) {
      expect(scale(1)).toBeCloseTo(200);
      expect(scale(100)).toBeCloseTo(20);
    }
    expect(linear(axis, 0, 99)(50.5)).toBeCloseTo(49.5);
    expect(logarithmic(axis, 0, 100)(10)).toBeCloseTo(50);
  });
});

describe("shortNames", () => {
  it("drops what all names begin with, but never a digit", () => {
    expect(shortNames(["client-00", "client-01", "client-12"])).toEqual({
      prefix: "client-",
      names: ["00", "01", "12"],
    });
    expect(shortNames(["client-10", "client-11"]).names).toEqual(["10", "11"]);
  });

  it("leaves names alone when there is nothing to drop or nothing would be left", () => {
    expect(shortNames(["alpha", "beta"])).toEqual({ prefix: "", names: ["alpha", "beta"] });
    expect(shortNames(["node", "node-2"])).toEqual({ prefix: "", names: ["node", "node-2"] });
    expect(shortNames(["client-00"])).toEqual({ prefix: "", names: ["client-00"] });
    expect(shortNames([])).toEqual({ prefix: "", names: [] });
  });
});

describe("spreadLabels", () => {
  it("moves labels that would touch apart, in their order, between top and bottom", () => {
    const out = spreadLabels([50, 52, 90], { top: 10, bottom: 100 });
    expect(out).not.toBeNull();
    const [a = 0, b = 0, c = 0] = out ?? [];
    expect(b - a).toBeGreaterThanOrEqual(16);
    expect(c).toBe(90);
  });

  it("pushes them up again when they would run out at the bottom", () => {
    const out = spreadLabels([96, 98], { top: 10, bottom: 100 });
    expect(out).toEqual([84, 100]);
  });

  it("gives up when a label would be far from its line, so that a legend is drawn", () => {
    expect(spreadLabels([50, 50, 50, 50, 50], { top: 10, bottom: 100 })).toBeNull();
  });
});

describe("standsClear", () => {
  const xs = [0, 10, 20, 60];
  it("is false when a mark within the label's width reaches up to it", () => {
    // tops in px from above: the mark at 10 is higher than the one at 20
    expect(standsClear(2, xs, [90, 40, 80, 95], 30, 3)).toBe(false);
  });
  it("is true when the neighbours stay under the label, or stand beside it", () => {
    expect(standsClear(1, xs, [90, 40, 80, 95], 30, 3)).toBe(true);
    expect(standsClear(3, xs, [10, 10, 10, 95], 30, 3)).toBe(true);
  });
  it("passes over a client without a score", () => {
    expect(standsClear(0, xs, [90, null, 95, 95], 30, 3)).toBe(true);
  });
});

describe("fittingLabels", () => {
  it("shows all labels that fit, and never two that touch", () => {
    expect(fittingLabels([0, 40, 80], [20, 20, 20], [])).toEqual([true, true, true]);
    expect(fittingLabels([0, 10, 20, 30], [16, 16, 16, 16], [])).toEqual([
      true,
      false,
      false,
      true,
    ]);
  });

  it("gives the preferred ones their place first", () => {
    expect(fittingLabels([0, 10, 20], [16, 16, 16], [false, true, false])).toEqual([
      false,
      true,
      false,
    ]);
  });
});
