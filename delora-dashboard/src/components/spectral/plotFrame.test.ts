import { describe, expect, it } from "vitest";

import { body } from "../../test/fixtures";
import {
  axisPlaces,
  cornersOf,
  equalAxes,
  farWalls,
  fitDistance,
  FOV,
  frameLines,
  numbered,
  piles,
  pixelAt,
  placeName,
  PLOT_PX,
  plotBox,
  plotView,
  type Vec3,
  type ViewPreset,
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
      axisPlaces(box, walls, 0.01).forEach((axis, i) => {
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
      const { name, grows, ticks } = axisPlaces(box, farWalls(from).walls, 0.01)[1];
      for (const at of [name, ...ticks.map((t) => t.at)])
        expect(project(at, from, 14, 0.3, 0.2)[0]).toBeLessThan(0);
      // beside every corner of the box, and its name over the upper end of the axis
      const left = Math.min(...cornersOf(box.half).map((c) => project(c, from, 14, 0.3, 0.2)[0]));
      for (const t of ticks) expect(project(t.at, from, 14, 0.3, 0.2)[0]).toBeLessThan(left);
      expect(name[1]).toBeGreaterThan(box.half[1]);
      expect(grows).toBe("left");
    }
  });

  it("lets the names on the floor grow away from the box", () => {
    for (const from of [
      [3, 2, 4],
      [-3, 2, 4],
      [-3, 2, -4],
      [3, -2, -4],
    ] as Vec3[]) {
      const places = axisPlaces(box, farWalls(from).walls, 0.01);
      for (const i of [0, 2] as const)
        expect(places[i].grows).toBe(
          project(places[i].name, from, 14, 0.3, 0.2)[0] < 0 ? "left" : "right",
        );
      expect(new Set([places[0].grows, places[2].grows]).size).toBe(2);
    }
  });

  it("names no axis that points at the reader", () => {
    expect(farWalls([0, 0, 5]).along).toBe(2);
    expect(farWalls([5, 0, 0]).along).toBe(0);
  });
});

describe("plotView, the labels around the 3D plot", () => {
  /** Rounds of every shape: flat or deep clouds, whose middle is far from the mean or near it. */
  const clouds = Array.from({ length: 80 }, (_, n) => {
    let seed = n + 1;
    const next = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
    const size = [1, 0.3 + 0.7 * next(), 0.3 + 0.7 * next()];
    const middle = size.map((v) => v * (next() - 0.5));
    return points.slice(0, 12).map((p) => ({
      ...p,
      raw: size.map((v, k) => (middle[k] ?? 0) + v * (next() - 0.5)),
    }));
  });

  interface Rect {
    text: string;
    left: number;
    right: number;
    top: number;
    bottom: number;
  }
  const LINE = 16;
  /** The words around the box as rectangles on the screen; 6 px a character at 12 px. */
  function labels(cloud: typeof points, width: number, preset: ViewPreset): Rect[] {
    const box = plotBox(cloud, width);
    const view = plotView(box, width, PLOT_PX);
    const { direction, distance } = view.camera[preset];
    const { walls, along } = farWalls(direction);
    const tanV = Math.tan((FOV * Math.PI) / 360);
    const onScreen = (at: Vec3): [number, number] => {
      const [x, y] = project(at, direction, distance, (tanV * width) / PLOT_PX, tanV);
      return [((1 + x) * width) / 2, ((1 - y) * PLOT_PX) / 2];
    };
    return axisPlaces(box, walls, pixelAt(distance, PLOT_PX)).flatMap((axis, i) => {
      if (i === along) return [];
      const [x, y] = onScreen(axis.name);
      const long = (view.narrow ? "13.6%" : "PC1 (13.6%)").length * 6;
      const tall = view.narrow ? 2 * LINE : LINE;
      const name = {
        text: `PC${String(i + 1)}`,
        left: axis.grows === "left" ? x - long : x,
        right: axis.grows === "left" ? x : x + long,
        // two lines grow away from the box as well
        top: i === 1 ? y + LINE / 2 - tall : y - LINE / 2,
        bottom: i === 1 ? y + LINE / 2 : y - LINE / 2 + tall,
      };
      const ticks = numbered(axis.ticks, view.narrow).map((t) => {
        const [tx, ty] = onScreen(t.at);
        const text = t.value.toFixed(box.axes[i]?.decimals ?? 1);
        const w = text.length * 6;
        const left = i === 1 ? tx - w : tx - w / 2;
        return { text, left, right: left + w, top: ty - LINE / 2, bottom: ty + LINE / 2 };
      });
      return [name, ...ticks];
    });
  }
  /** Two words that touch; the line of a text is a little higher than its letters. */
  const touch = (a: Rect, b: Rect) =>
    Math.min(a.right, b.right) > Math.max(a.left, b.left) &&
    Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 3;

  describe.each([
    ["a laptop", 637],
    ["a wide screen", 1100],
    ["a phone", 324],
  ])("on %s", (_, width) => {
    it.each(["reset", "top", "side"] as const)("keeps them apart in the view %s", (preset) => {
      for (const cloud of [points, ...clouds]) {
        const all = labels(cloud, width, preset);
        const touching = all.flatMap((a, i) =>
          all
            .slice(i + 1)
            .filter((b) => touch(a, b))
            .map((b) => `${a.text} and ${b.text}`),
        );
        expect(touching).toEqual([]);
      }
    });

    it.each(["reset", "top", "side"] as const)("keeps them in the picture of %s", (preset) => {
      const cut = [points, ...clouds]
        .flatMap((cloud) => labels(cloud, width, preset))
        .filter((l) => l.left < 0 || l.right > width || l.top < 0 || l.bottom > PLOT_PX);
      expect(cut).toEqual([]);
    });
  });

  it.each([637, 324])("numbers the longest axis at two places at least, %i px wide", (width) => {
    for (const cloud of [points, ...clouds]) {
      const { half, axes } = plotBox(cloud, width);
      const longest = axes[half.indexOf(Math.max(...half)) as 0 | 1 | 2];
      expect(longest.ticks.length).toBeGreaterThanOrEqual(2);
    }
  });

  it("gives the plot more than half of a phone", () => {
    const box = plotBox(points);
    const { direction, distance } = plotView(box, 324, PLOT_PX).camera.reset;
    const tanV = Math.tan((FOV * Math.PI) / 360);
    const xs = cornersOf(box.half).map(
      (c) => project(c, direction, distance, (tanV * 324) / PLOT_PX, tanV)[0],
    );
    expect((Math.max(...xs) - Math.min(...xs)) / 2).toBeGreaterThan(0.6);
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

  it("makes one group of marks that overlap in a row, so that two counts never collide", () => {
    const row = [
      [100, 100],
      [106, 100],
      [103, 100],
      [140, 100],
    ];
    expect(piles(row, 4)).toEqual([[0, 1, 2]]);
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
