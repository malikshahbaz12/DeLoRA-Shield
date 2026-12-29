/**
 * Arithmetic for the console's own charts: axes, scales and short names. Nothing is drawn here.
 */
export interface Axis {
  min: number;
  max: number;
  ticks: number[];
  /** Decimals needed to print the ticks without repeating a value. */
  decimals: number;
}

/** The step of 1, 2 or 5 times a power of ten that divides `span` into about `count` parts. */
export function niceStep(span: number, count: number): number {
  if (!(span > 0)) return 1;
  const raw = span / Math.max(1, count);
  const power = 10 ** Math.floor(Math.log10(raw));
  const factor = [1, 2, 5, 10].find((f) => f * power >= raw * (1 - 1e-9)) ?? 10;
  return factor * power;
}

const clean = (v: number) => Number(v.toPrecision(12));

/**
 * An axis over `values`: always contains `include` (zero unless given), leaves some headroom above
 * the highest value, and has its ticks at round numbers. A given `domain` is used as it is.
 */
export function axisFor(
  values: readonly number[],
  {
    include = [0],
    count = 4,
    headroom = 0.08,
    domain,
  }: {
    include?: readonly number[];
    count?: number;
    headroom?: number;
    domain?: readonly [number, number];
  } = {},
): Axis {
  const all = [...values, ...include].filter((v) => Number.isFinite(v));
  let min = domain?.[0] ?? Math.min(...all);
  let max = domain?.[1] ?? Math.max(...all);
  if (!(max > min)) {
    min = Number.isFinite(min) ? min : 0;
    max = min + 1;
  } else if (domain === undefined) {
    const span = max - min;
    max += span * headroom;
    if (min < 0) min -= span * headroom;
  }
  const step = niceStep(max - min, count);
  const first = Math.ceil(min / step - 1e-9);
  const last = Math.floor(max / step + 1e-9);
  const ticks = Array.from({ length: Math.max(1, last - first + 1) }, (_, i) =>
    clean((first + i) * step),
  );
  return { min, max, ticks, decimals: Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) };
}

/** A logarithmic axis over positive values, with a tick at every power of ten and at 2 and 5. */
export function logAxisFor(values: readonly number[]): Axis {
  const positive = values.filter((v) => v > 0);
  if (positive.length === 0) return { min: 1, max: 10, ticks: [1, 10], decimals: 0 };
  const min = Math.min(...positive);
  const max = Math.max(...positive) * 1.25;
  const low = 10 ** Math.floor(Math.log10(min));
  const ticks: number[] = [];
  for (let power = low; power <= max; power *= 10) {
    for (const f of [1, 2, 5]) {
      const t = clean(f * power);
      if (t >= low && t <= max) ticks.push(t);
    }
  }
  const decades = ticks.filter(isPowerOfTen);
  const shown = ticks.length > 7 && decades.length > 1 ? decades : ticks;
  return {
    min: Math.min(low, min),
    max,
    ticks: shown,
    decimals: Math.max(0, -Math.floor(Math.log10(shown[0] ?? 1) + 1e-9)),
  };
}

function isPowerOfTen(v: number): boolean {
  const e = Math.log10(v);
  return Math.abs(e - Math.round(e)) < 1e-9;
}

/** Position of a value between two pixels. */
export function linear(axis: Pick<Axis, "min" | "max">, from: number, to: number) {
  return (v: number) => from + ((v - axis.min) / (axis.max - axis.min)) * (to - from);
}

export function logarithmic(axis: Pick<Axis, "min" | "max">, from: number, to: number) {
  const a = Math.log10(axis.min);
  const b = Math.log10(axis.max);
  return (v: number) => from + ((Math.log10(Math.max(v, axis.min)) - a) / (b - a)) * (to - from);
}

/**
 * Names without their common beginning, for labels under a plot:
 * client-00, client-01 -> prefix "client-", names 00 and 01. Digits stay with the name.
 */
export function shortNames(ids: readonly string[]): { prefix: string; names: string[] } {
  const first = ids[0];
  if (first === undefined || ids.length < 2) return { prefix: "", names: [...ids] };
  let n = first.length;
  for (const id of ids) while (!id.startsWith(first.slice(0, n))) n -= 1;
  const prefix = first.slice(0, n).replace(/\d+$/, "");
  const names = ids.map((id) => id.slice(prefix.length));
  return names.some((x) => x === "") ? { prefix: "", names: [...ids] } : { prefix, names };
}

/**
 * Moves labels at the ends of lines apart so that none touch, keeping their order and staying
 * between `top` and `bottom`. Null when a label would end up more than `reach` px from its line:
 * then a legend is clearer.
 */
export function spreadLabels(
  ys: readonly number[],
  {
    top,
    bottom,
    gap = 16,
    reach = 20,
  }: { top: number; bottom: number; gap?: number; reach?: number },
): number[] | null {
  const order = ys.map((_, i) => i).sort((a, b) => (ys[a] ?? 0) - (ys[b] ?? 0));
  const out = [...ys];
  let previous = Number.NEGATIVE_INFINITY;
  for (const i of order) {
    out[i] = Math.max(out[i] ?? 0, previous + gap, top);
    previous = out[i];
  }
  let next = Number.POSITIVE_INFINITY;
  for (const i of [...order].reverse()) {
    out[i] = Math.min(out[i] ?? 0, next - gap, bottom);
    next = out[i];
  }
  return out.every((v, i) => Math.abs(v - (ys[i] ?? 0)) <= reach) &&
    (out[order[0] ?? 0] ?? 0) >= top - gap
    ? out
    : null;
}

/**
 * Whether a label over mark `i` stands clear of its neighbours: none within its width reaches up
 * to its foot. `tops` are the upper ends of the marks (null: nothing drawn), `wide` is the width
 * of the label and `half` half of a mark's.
 */
export function standsClear(
  i: number,
  xs: readonly number[],
  tops: readonly (number | null)[],
  wide: number,
  half: number,
): boolean {
  const own = tops[i];
  if (own === null || own === undefined) return false;
  return xs.every((x, j) => {
    const top = tops[j];
    if (j === i || top === null || top === undefined) return true;
    return Math.abs(x - (xs[i] ?? 0)) >= wide / 2 + half || top >= own - LABEL_FOOT;
  });
}
/** How far above its mark a label's foot stands. */
const LABEL_FOOT = 4;

/**
 * Which labels fit under marks at `xs` when each needs `widths[i]` px: the preferred ones first,
 * then the others, never two that touch.
 */
export function fittingLabels(
  xs: readonly number[],
  widths: readonly number[],
  preferred: readonly boolean[],
  gap = 6,
): boolean[] {
  const shown = xs.map(() => false);
  const free = (i: number) =>
    xs.every(
      (x, j) =>
        !shown[j] || Math.abs(x - (xs[i] ?? 0)) >= ((widths[i] ?? 0) + (widths[j] ?? 0)) / 2 + gap,
    );
  for (const want of [true, false]) {
    xs.forEach((_, i) => {
      if ((preferred[i] ?? false) === want && !shown[i] && free(i)) shown[i] = true;
    });
  }
  return shown;
}
