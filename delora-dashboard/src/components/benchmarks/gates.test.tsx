import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { gatePlace, GateScale, gateScaleMax } from "./GateScale";
import type { Gate } from "./gates";

const gates = (body("results") as Schemas["Results"]).gates;
const gate = (over: Partial<Gate>): Gate => {
  const first = gates[0];
  if (first === undefined) throw new Error("no gate was recorded");
  return { ...first, ...over };
};
const left = (e: Element | null | undefined) =>
  Number.parseFloat((e as HTMLElement | null)?.style.left ?? "");

describe("gateScaleMax", () => {
  it("shows every recorded target and measurement inside its ruler", () => {
    for (const g of gates) {
      const max = gateScaleMax(g);
      expect(max, g.id).toBeGreaterThan(0);
      expect(g.target, g.id).toBeLessThanOrEqual(max);
      expect(g.measured ?? 0, g.id).toBeLessThanOrEqual(max);
    }
  });

  it("ends at 100% for large rates and stays readable for small ones", () => {
    expect(gateScaleMax(gate({ unit: "ratio", target: 0.8, measured: 0.875 }))).toBe(1);
    expect(gateScaleMax(gate({ unit: "ratio", target: 0.05, measured: 0.02 }))).toBeCloseTo(0.1);
    expect(gateScaleMax(gate({ unit: "ratio", target: 0, measured: null }))).toBe(0.01);
    expect(gateScaleMax(gate({ unit: "s", target: 2, measured: 0.2 }))).toBe(2.5);
  });
});

describe("gatePlace", () => {
  it("puts the target of every gate at the middle, and nothing outside the ruler", () => {
    for (const g of gates) {
      const { at } = gatePlace(g);
      expect(at(g.target), g.id).toBeCloseTo(50);
      for (const v of [0, g.measured ?? 0, g.count?.low ?? 0, g.count?.high ?? 0]) {
        expect(at(v), g.id).toBeGreaterThanOrEqual(0);
        expect(at(v), g.id).toBeLessThanOrEqual(100);
      }
    }
  });

  it("stays linear from zero in the gate's own unit", () => {
    const seconds = gatePlace(
      gate({ comparison: "lt", unit: "s", target: 2, measured: 0.8, count: null }),
    );
    expect(seconds.at(0)).toBeCloseTo(0);
    expect(seconds.at(0.8)).toBeCloseTo(20);
    expect(gatePlace(gate({ unit: "ratio", target: 0.8, measured: 0.667 })).at(1)).toBeCloseTo(
      62.5,
    );
  });
});

describe("GateScale", () => {
  it("puts the band on the side of the target that passes", () => {
    renderWithClient(
      <>
        <GateScale gate={gate({ comparison: "ge", unit: "ratio", target: 0.8, measured: 0.875 })} />
        <GateScale gate={gate({ comparison: "lt", unit: "s", target: 2, measured: 0.2 })} />
      </>,
    );
    const [atLeast, below] = screen.getAllByTestId("gate-scale");
    const band = (scale: Element | undefined) => scale?.children[1] as HTMLElement | undefined;
    expect(left(band(atLeast))).toBeCloseTo(50);
    expect(left(band(below))).toBeCloseTo(0);
    expect(band(below)?.style.right).toBe("50%");
    const dot = (scale: Element | undefined) => scale?.children[3];
    expect(left(dot(atLeast))).toBeCloseTo(54.6875);
    expect(left(dot(below))).toBeCloseTo(5);
  });

  it("has no dot for a gate nobody has measured", () => {
    renderWithClient(<GateScale gate={gate({ measured: null, status: "not_measured" })} />);
    expect(screen.getByTestId("gate-scale").children).toHaveLength(3);
  });
});
