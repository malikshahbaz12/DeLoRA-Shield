import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { GateScale, gateScaleMax } from "./GateScale";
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
    expect(left(band(atLeast))).toBeCloseTo(80);
    expect(band(below)?.style.width).toBe("80%");
    const dot = (scale: Element | undefined) => scale?.children[3];
    expect(left(dot(atLeast))).toBeCloseTo(87.5);
    expect(left(dot(below))).toBeCloseTo(8);
  });

  it("has no dot for a gate nobody has measured", () => {
    renderWithClient(<GateScale gate={gate({ measured: null, status: "not_measured" })} />);
    expect(screen.getByTestId("gate-scale").children).toHaveLength(3);
  });
});
