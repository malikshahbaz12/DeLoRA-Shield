/**
 * The frame around the clients in PCA space: ranges, ticks and the view that shows all of it.
 * Coordinates are the projection's own (`raw`), and one unit has the same length along every axis,
 * because the distance between two clients is what the plot is read for. Nothing is drawn here.
 */
import { axisFor, type Axis } from "../charts/plot";
import type { ProjectionPoint } from "./projection";

export type Vec3 = [number, number, number];

/** Height of the plot, the same in 2D and 3D so that switching moves nothing. */
export const PLOT_PX = 420;

/** The least distance between two ticks of the flat plot. */
const TICK_PX = 56;
/** The longest side of the 3D box, in scene units. */
const SIDE = 3.2;
/** Room between the outermost client and the wall, as a share of the longest side. */
const ROOM = 0.08;
/** The shortest side of the box, as a share of the longest: a flat cloud keeps some depth. */
const THINNEST = 0.3;

function middle(values: readonly number[]): { mid: number; half: number } {
  if (values.length === 0) return { mid: 0, half: 0 };
  const low = Math.min(...values);
  const high = Math.max(...values);
  return { mid: (low + high) / 2, half: (high - low) / 2 };
}

/**
 * Both axes of the flat plot, for a frame of `width` by `height` px that keeps `margin` px free
 * around the outermost client. The direction that needs more room sets the scale of both.
 */
export function equalAxes(
  xs: readonly number[],
  ys: readonly number[],
  width: number,
  height: number,
  margin: number,
): { x: Axis; y: Axis } {
  const a = middle(xs);
  const b = middle(ys);
  const room = (px: number) => Math.max(1, px / 2 - margin);
  const perPx = Math.max(a.half / room(width), b.half / room(height)) || 1 / room(height);
  const axis = (mid: number, px: number) =>
    axisFor([], {
      domain: [mid - (perPx * px) / 2, mid + (perPx * px) / 2],
      count: px / TICK_PX,
    });
  return { x: axis(a.mid, width), y: axis(b.mid, height) };
}

export interface PlotBox {
  /** Scene units per unit of the projection. */
  scale: number;
  /** The projection's coordinates of the middle of the box. */
  centre: Vec3;
  /** Half of each side, in scene units. */
  half: Vec3;
  axes: [Axis, Axis, Axis];
}

const three = <T>(f: (i: 0 | 1 | 2) => T): [T, T, T] => [f(0), f(1), f(2)];

/** The box that holds every client with some room around them. */
export function plotBox(points: readonly ProjectionPoint[]): PlotBox {
  const spans = three((i) => middle(points.map((p) => p.raw[i] ?? 0)));
  const longest = Math.max(...spans.map((s) => s.half)) || 1;
  const room = longest * 2 * ROOM;
  const halves = three((i) => Math.max(spans[i].half + room, longest * THINNEST));
  const scale = SIDE / 2 / (longest + room);
  return {
    scale,
    centre: three((i) => spans[i].mid),
    half: three((i) => halves[i] * scale),
    axes: three((i) =>
      axisFor([], {
        domain: [spans[i].mid - halves[i], spans[i].mid + halves[i]],
        count: (4 * halves[i]) / (longest + room),
      }),
    ),
  };
}

/** Where a client stands in the scene. */
export function inBox(box: PlotBox, p: ProjectionPoint): Vec3 {
  return three((i) => ((p.raw[i] ?? 0) - box.centre[i]) * box.scale);
}

/** Where a tick of axis `i` stands in the scene, along that axis. */
export function tickAt(box: PlotBox, i: 0 | 1 | 2, value: number): number {
  return (value - box.centre[i]) * box.scale;
}

export function cornersOf(half: Vec3): Vec3[] {
  return [-1, 1].flatMap((x) =>
    [-1, 1].flatMap((y) => [-1, 1].map((z): Vec3 => [x * half[0], y * half[1], z * half[2]])),
  );
}

const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const unit = (a: Vec3): Vec3 => {
  const length = Math.hypot(...a) || 1;
  return [a[0] / length, a[1] / length, a[2] / length];
};

/**
 * How far from the middle of the box a camera in `direction` must stand to see all eight corners.
 * `tanH` and `tanV` are the tangents of half its field of view across and up.
 */
export function fitDistance(direction: Vec3, half: Vec3, tanH: number, tanV: number): number {
  const z = unit(direction);
  // Straight from above, "up" in the picture is away from the reader.
  const x = unit(cross(Math.abs(z[1]) > 0.999 ? [0, 0, -1] : [0, 1, 0], z));
  const y = cross(z, x);
  return Math.max(
    ...cornersOf(half).map(
      (c) => dot(c, z) + Math.max(Math.abs(dot(c, x)) / tanH, Math.abs(dot(c, y)) / tanV),
    ),
  );
}

export interface FarWalls {
  /** For each axis, the side (-1 or 1) of the wall behind the clients. */
  walls: Vec3;
  /** The axis that points at the reader: its ticks would all fall on one spot. */
  along: 0 | 1 | 2 | null;
}

/** Which three walls of the box are behind the clients for a camera at `position`. */
export function farWalls(position: Vec3): FarWalls {
  const towards = unit(position);
  const along = ([0, 1, 2] as const).find((i) => Math.abs(towards[i]) > 0.985);
  return { walls: three((i) => (position[i] < 0 ? 1 : -1)), along: along ?? null };
}

const AXES = [0, 1, 2] as const;
type AxisIndex = (typeof AXES)[number];

/** A point given by the coordinates along two axes and one more. */
function point3(i: AxisIndex, a: number, j: AxisIndex, b: number, k: AxisIndex, c: number): Vec3 {
  const out: Vec3 = [0, 0, 0];
  out[i] = a;
  out[j] = b;
  out[k] = c;
  return out;
}

/** The two other axes. */
const others = (i: AxisIndex): [AxisIndex, AxisIndex] =>
  i === 0 ? [1, 2] : i === 1 ? [0, 2] : [0, 1];

export interface FrameLines {
  /** Pairs of ends. */
  edges: Vec3[];
  grid: Vec3[];
  /** The lines through zero, the mean of the round's updates. */
  zero: Vec3[];
}

/** The box as lines: its nine edges behind the clients, and the ticks ruled on the far walls. */
export function frameLines(box: PlotBox, walls: Vec3): FrameLines {
  const { half } = box;
  const out: FrameLines = { edges: [], grid: [], zero: [] };
  for (const i of AXES) {
    const [j, k] = others(i);
    for (const a of [-1, 1])
      for (const b of [-1, 1])
        if (a === walls[j] || b === walls[k])
          out.edges.push(
            point3(i, -half[i], j, a * half[j], k, b * half[k]),
            point3(i, half[i], j, a * half[j], k, b * half[k]),
          );
    for (const t of box.axes[i].ticks) {
      const at = tickAt(box, i, t);
      const lines = t === 0 ? out.zero : out.grid;
      for (const [wall, free] of [
        [j, k],
        [k, j],
      ] as const)
        lines.push(
          point3(i, at, wall, walls[wall] * half[wall], free, -half[free]),
          point3(i, at, wall, walls[wall] * half[wall], free, half[free]),
        );
    }
  }
  return out;
}

export interface AxisPlaces {
  /** The middle of the axis's name. */
  name: Vec3;
  ticks: { value: number; from: Vec3; to: Vec3; at: Vec3 }[];
}

const TICK = 0.08;
const TICK_LABEL = 0.22;
const NAME = 0.52;
/** PC2's labels end where they are placed, so its name stands clear of its widest tick label. */
const SIDE_NAME = 0.74;

/**
 * Where the ticks and the name of each axis stand, always outside the outline of the box: PC1 and
 * PC3 under the near edges of the floor, PC2 along the upright edge at the left of the picture.
 */
export function axisPlaces(box: PlotBox, walls: Vec3): [AxisPlaces, AxisPlaces, AxisPlaces] {
  const { half } = box;
  const near = (i: AxisIndex) => -walls[i];
  // Two upright edges lie on the outline; which one is at the left turns with the camera.
  const [left, front] =
    near(0) * near(2) > 0 ? ([walls[0], near(2)] as const) : ([near(0), walls[2]] as const);
  // For each axis: a point of its edge, and the way out of the box from there.
  const edge: [Vec3, Vec3, Vec3] = [
    [0, walls[1] * half[1], near(2) * half[2]],
    [left * half[0], 0, front * half[2]],
    [near(0) * half[0], walls[1] * half[1], 0],
  ];
  const out: [Vec3, Vec3, Vec3] = [
    [0, walls[1] * 0.8, near(2) * 0.6],
    [left * Math.SQRT1_2, 0, front * Math.SQRT1_2],
    [near(0) * 0.6, walls[1] * 0.8, 0],
  ];
  return three((i) => {
    const at = (along: number, away: number): Vec3 =>
      three((k) => (k === i ? along : edge[i][k] + out[i][k] * away));
    return {
      name: at(0, i === 1 ? SIDE_NAME : NAME),
      ticks: box.axes[i].ticks.map((value) => {
        const t = tickAt(box, i, value);
        return {
          value,
          from: at(t, 0),
          to: at(t, TICK),
          at: at(t, i === 1 ? TICK * 2 : TICK_LABEL),
        };
      }),
    };
  });
}

/**
 * Clients whose marks cover each other, as groups of indexes: all within `reach` of the first. A
 * ring that sends one update eight times looks like one client otherwise.
 */
export function piles(places: readonly (readonly number[])[], reach: number): number[][] {
  const taken = new Set<number>();
  return places.flatMap((a, i) => {
    if (taken.has(i)) return [];
    const near = places.flatMap((b, j) =>
      j >= i && !taken.has(j) && Math.hypot(...a.map((v, k) => v - (b[k] ?? 0))) <= reach
        ? [j]
        : [],
    );
    if (near.length < 2) return [];
    for (const j of near) taken.add(j);
    return [near];
  });
}

export interface PlotLabel {
  /** The client the label stands at. */
  id: string;
  text: string;
  /** "name" for a client the reader chose, "pile" for a count of clients on one spot. */
  kind: "name" | "pile";
}

/** What is written into the plot: the chosen clients by name, and how many one mark hides. */
export function plotLabels(
  ids: readonly string[],
  groups: readonly (readonly number[])[],
  chosen: ReadonlySet<string>,
): PlotLabel[] {
  const group = new Map(groups.flatMap((g) => g.map((i) => [ids[i] ?? "", g.length] as const)));
  const names = ids
    .filter((id) => chosen.has(id))
    .map((id): PlotLabel => {
      const n = group.get(id) ?? 1;
      return { id, text: n > 1 ? `${id} and ${String(n - 1)} more` : id, kind: "name" };
    });
  const counts = groups
    .filter((g) => !g.some((i) => chosen.has(ids[i] ?? "")))
    .map((g): PlotLabel => {
      const id = ids[g[0] ?? 0] ?? "";
      return { id, text: `${String(g.length)} clients`, kind: "pile" };
    });
  return [...names, ...counts];
}

/** A client's name in the flat plot: its anchor point, and which end of the text stands there. */
export interface NamePlace {
  x: number;
  y: number;
  anchor: "start" | "middle" | "end";
}

const MARK_PX = 8;
const TEXT_PX = 8;

/**
 * The place for a name `width` px wide beside, over or under its mark that hides the fewest other
 * marks and stays inside the frame; at the right when nothing is in the way.
 */
export function placeName(
  [x, y]: readonly [number, number],
  width: number,
  marks: readonly (readonly [number, number])[],
  frame: { left: number; right: number; top: number; bottom: number },
): NamePlace {
  const places: NamePlace[] = [
    { x: x + 20, y, anchor: "start" },
    { x: x - 20, y, anchor: "end" },
    { x, y: y - 24, anchor: "middle" },
    { x, y: y + 24, anchor: "middle" },
  ];
  const cost = (p: NamePlace) => {
    const from = p.anchor === "start" ? p.x : p.anchor === "end" ? p.x - width : p.x - width / 2;
    const cut =
      from < frame.left ||
      from + width > frame.right ||
      p.y - TEXT_PX < frame.top ||
      p.y + TEXT_PX > frame.bottom;
    const hidden = marks.filter(
      ([mx, my]) =>
        (mx !== x || my !== y) &&
        mx > from - MARK_PX &&
        mx < from + width + MARK_PX &&
        Math.abs(my - p.y) < TEXT_PX + MARK_PX,
    );
    return hidden.length + (cut ? marks.length + 1 : 0);
  };
  return places.reduce((best, p) => (cost(p) < cost(best) ? p : best));
}
