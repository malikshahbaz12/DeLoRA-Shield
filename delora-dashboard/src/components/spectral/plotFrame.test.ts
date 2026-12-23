import { describe, expect, it } from "vitest";

import { body } from "../../test/fixtures";
import {
  axisPlaces,
  cornersOf,
  equalAxes,
  farWalls,
  fitDistance,
  frameLines,
  piles,
  placeName,
  plotBox,
  type Vec3,
} from "./plotFrame";
import type { Projection } from "./projection";

const { points } = body("projection") as Projection;
const along = (i: number) => points.map((p) => p.raw[i] ?? 0);

describe("equalAxes, the frame of the flat plot", () => {
  const { x, y } = equalAxes(along(0), along(1), 600, 380, 16);

  it("gives a distance the same length in both directions, so close clients look close", () => {
    expect(600 / (x.max - x.min)).toBeCloseTo(380 / (y.max - y.min), 9);
  });

  it("holds every client with room for its mark", () => {
    const perPx = (x.max - x.min) / 600;
    for (const [axis, values] of [
      [x, along(0)],
      [y, along(1)],
    ] as const) {
      expect(Math.min(...values) - axis.min).toBeGreaterThanOrEqual(16 * perPx - 1e-9);
      expect(axis.max - Math.max(...values)).toBeGreaterThanOrEqual(16 * perPx - 1e-9);
    }
  });

  it("has the same step on both axes, at round numbers inside the frame", () => {
    const step = (t: number[]) => Number(((t[1] ?? 0) - (t[0] ?? 0)).toPrecision(9));
    expect(step(x.ticks)).toBe(step(y.ticks));
    expect(y.ticks.length).toBeGreaterThanOrEqual(3);
    for (const a of [x, y]) for (const t of a.ticks) expect(t >= a.min && t <= a.max).toBe(true);
  });

  it("still has a frame when every client stands on one spot", () => {
    const same = equalAxes([0, 0], [0, 0], 600, 380, 16);
    expect(same.x.max).toBeGreaterThan(same.x.min);
    expect(same.x.ticks).toContain(0);
  });
});

describe("plotBox, the frame of the 3D plot", () => {
  const box = plotBox(points);

  it("holds every client, with one scale for the three components", () => {
    for (const p of points)
      box.half.forEach((half, i) => {
        const at = ((p.raw[i] ?? 0) - (box.centre[i] ?? 0)) * box.scale;
        expect(Math.abs(at)).toBeLessThan(half);
      });
    box.axes.forEach((axis, i) => {
      expect(((axis.max - axis.min) * box.scale) / 2).toBeCloseTo(box.half[i] ?? 0, 9);
      for (const t of axis.ticks) expect(t >= axis.min && t <= axis.max).toBe(true);
    });
  });

  it("keeps its depth when the clients differ in two components only", () => {
    const flat = plotBox(points.map((p) => ({ ...p, raw: [p.raw[0] ?? 0, p.raw[1] ?? 0, 0] })));
    expect(flat.half[2]).toBeGreaterThan(0.2);
  });

  it.each([
    ["the first view", [0.62, 0.36, 0.7]],
    ["the view from the front", [0, 0, 1]],
    ["the view from the side", [1, 0, 0]],
    ["the view from above", [0, 1, 0]],
  ] as [string, Vec3][])("is wholly in the picture from %s", (_, direction) => {
    const tanH = 0.55;
    const tanV = 0.4;
    const distance = fitDistance(direction, box.half, tanH, tanV);
    const seen = cornersOf(box.half).map((c) => project(c, direction, distance, tanH, tanV));
    for (const [x, y] of seen) {
      expect(Math.abs(x)).toBeLessThanOrEqual(1 + 1e-9);
      expect(Math.abs(y)).toBeLessThanOrEqual(1 + 1e-9);
    }
    // and no smaller than it has to be: some corner touches the edge
    expect(Math.max(...seen.flat().map(Math.abs))).toBeCloseTo(1, 6);
  });

  it("puts its walls behind the clients, seen from where the camera is", () => {
    expect(farWalls([3, 2, 4])).toEqual({ walls: [-1, -1, -1], along: null });
    expect(farWalls([-3, -2, 4])).toEqual({ walls: [1, 1, -1], along: null });
  });

  it("draws the nine edges behind the clients and leaves the three in front open", () => {
    const { edges } = frameLines(box, [-1, -1, -1]);
    expect(edges).toHaveLength(9 * 2);
    // the three edges that meet at the corner nearest to the reader
    const near = box.half;
    expect(edges.filter((end) => end.every((v, i) => v === near[i]))).toHaveLength(0);
  });

  it("rules its walls at the ticks, the lines through the mean in their own colour", () => {
    const { grid, zero } = frameLines(box, [-1, -1, -1]);
    const n = box.axes.map((a) => a.ticks.length);
    // every tick of an axis rules the two walls that the axis lies in
    expect((grid.length + zero.length) / 2).toBe(2 * n.reduce((a, b) => a + b, 0));
    expect(zero.length / 2).toBe(2 * box.axes.filter((a) => a.ticks.includes(0)).length);
  });

  it("sets ticks and names outside the box, whichever way it is turned", () => {
    for (const walls of [
      [-1, -1, -1],
      [1, -1, -1],
      [1, 1, 1],
    ] as Vec3[]) {
      axisPlaces(box, walls).forEach((axis, i) => {
        expect(axis.ticks.map((t) => t.value)).toEqual(box.axes[i]?.ticks);
        for (const at of [axis.name, ...axis.ticks.map((t) => t.at)])
          expect(at.some((v, k) => Math.abs(v) > (box.half[k] ?? 0))).toBe(true);
      });
    }
  });

  it("keeps PC2 on the left of the picture, from wherever the box is seen", () => {
    for (const from of [
      [3, 2, 4],
      [-3, 2, 4],
      [-3, 2, -4],
      [3, -2, -4],
    ] as Vec3[]) {
      const { name, ticks } = axisPlaces(box, farWalls(from).walls)[1];
      for (const at of [name, ...ticks.map((t) => t.at)])
        expect(project(at, from, 14, 0.3, 0.2)[0]).toBeLessThan(0);
      // and outside every corner of the box
      const left = Math.min(...cornersOf(box.half).map((c) => project(c, from, 14, 0.3, 0.2)[0]));
      expect(project(name, from, 14, 0.3, 0.2)[0]).toBeLessThan(left);
    }
  });

  it("names no axis that points at the reader", () => {
    expect(farWalls([0, 0, 5]).along).toBe(2);
    expect(farWalls([5, 0, 0]).along).toBe(0);
  });
});

describe("piles, clients that hide each other", () => {
  it("finds the clients that stand on one spot, and nobody who only stands near", () => {
    const at = [
      [100, 100],
      [300, 50],
      [101, 100],
      [100, 102],
      [112, 100],
    ];
    expect(piles(at, 4)).toEqual([[0, 2, 3]]);
  });

  it("finds none in the recorded round, whose clients can all be seen", () => {
    const box = plotBox(points);
    expect(
      piles(
        points.map((p) => p.raw.map((v) => v * box.scale)),
        0.04,
      ),
    ).toEqual([]);
  });
});

describe("placeName, the name of one client among the marks", () => {
  const frame = { left: 0, right: 600, top: 0, bottom: 400 };

  it("stands at the right of its mark while nothing is there", () => {
    expect(placeName([300, 200], 66, [[300, 200]], frame)).toEqual({
      x: 320,
      y: 200,
      anchor: "start",
    });
  });

  it("goes to the side that hides the fewest other clients", () => {
    const cluster: [number, number][] = [
      [330, 200],
      [345, 205],
      [350, 192],
    ];
    expect(placeName([300, 200], 66, cluster, frame).anchor).toBe("end");
    const both: [number, number][] = [...cluster, [270, 200]];
    expect(placeName([300, 200], 66, both, frame)).toMatchObject({ x: 300, anchor: "middle" });
  });

  it("never leaves the frame", () => {
    expect(placeName([560, 200], 66, [], frame).anchor).toBe("end");
    expect(placeName([40, 6], 66, [[70, 6]], frame).y).toBeGreaterThan(6);
  });
});

/** Where a corner falls in the picture: -1 to 1 across and up. */
function project(
  c: Vec3,
  towards: Vec3,
  distance: number,
  tanH: number,
  tanV: number,
): [number, number] {
  const length = Math.hypot(...towards);
  const z = towards.map((v) => v / length) as Vec3;
  const up: Vec3 = Math.abs(z[1]) > 0.999 ? [0, 0, -1] : [0, 1, 0];
  const cross = (a: Vec3, b: Vec3): Vec3 => [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
  const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const raw = cross(up, z);
  const x = raw.map((v) => v / Math.hypot(...raw)) as Vec3;
  const y = cross(z, x);
  const depth = distance - dot(c, z);
  return [dot(c, x) / (depth * tanH), dot(c, y) / (depth * tanV)];
}
