/**
 * WCAG 2.2 contrast for every text-on-background and graphic-on-background token pair of the one
 * theme (I-25). Text must reach 4.5:1; graphics (verdict marks, chart marks, 3D shapes, the focus
 * ring) 3:1. Values are read from tokens.css itself, so the test follows any token change.
 */
import { describe, expect, it } from "vitest";

import css from "./tokens.css?raw";

function rootTokens(): Record<string, string> {
  const start = css.indexOf(":root {");
  if (start < 0) throw new Error("no :root block in tokens.css");
  const body = css.slice(start, css.indexOf("}", start));
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/--(ds-[a-z-]+):\s*(#[0-9a-f]{6})/gi)) {
    if (m[1] !== undefined && m[2] !== undefined) out[m[1]] = m[2].toLowerCase();
  }
  return out;
}

const T = rootTokens();

function luminance(hex: string): number {
  const channel = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const SURFACES = ["ds-canvas", "ds-surface", "ds-surface-sunken"] as const;

const TEXT: [string, string][] = [
  ...SURFACES.map((s): [string, string] => ["ds-ink", s]),
  ...SURFACES.map((s): [string, string] => ["ds-ink-muted", s]),
  ["ds-ink-subtle", "ds-surface"],
  ["ds-ink", "ds-accent-weak"],
  ["ds-accent", "ds-canvas"],
  ["ds-accent", "ds-surface"],
  ["ds-accent", "ds-accent-weak"],
  ["ds-accent-hover", "ds-surface"],
  ["ds-surface", "ds-accent"],
  ["ds-surface", "ds-accent-hover"],
  ["ds-allow", "ds-allow-bg"],
  ["ds-quarantine", "ds-quarantine-bg"],
  ["ds-block", "ds-block-bg"],
  ["ds-reject", "ds-reject-bg"],
  ["ds-ink", "ds-quarantine-bg"],
  ["ds-allow", "ds-surface"],
  ["ds-quarantine", "ds-surface"],
  ["ds-block", "ds-surface"],
  ["ds-reject", "ds-surface"],
];

const GRAPHICS: [string, string][] = [
  ...SURFACES.map((s): [string, string] => ["ds-accent", s]), // focus ring, selection
  ...(["ds-allow", "ds-quarantine", "ds-block", "ds-reject"] as const).flatMap((v) =>
    (["ds-surface", "ds-canvas"] as const).map((s): [string, string] => [v, s]),
  ),
  ["ds-ink-muted", "ds-surface"], // chart axes
];

describe("single theme tokens", () => {
  it("defines every token of the PRODUCTION ADDENDUM with its exact value", () => {
    expect(T).toEqual({
      "ds-canvas": "#f5f6f8",
      "ds-surface": "#ffffff",
      "ds-surface-sunken": "#eef0f3",
      "ds-border": "#dde1e6",
      "ds-border-strong": "#c3c9d1",
      "ds-ink": "#141a23",
      "ds-ink-muted": "#4b5563",
      "ds-ink-subtle": "#6b7280",
      "ds-accent": "#1d4ed8",
      "ds-accent-hover": "#1e40af",
      "ds-accent-weak": "#e8eefc",
      "ds-allow": "#157f3d",
      "ds-allow-bg": "#e7f5ec",
      "ds-quarantine": "#a15c07",
      "ds-quarantine-bg": "#fdf3e1",
      "ds-block": "#b42318",
      "ds-block-bg": "#fdecea",
      "ds-reject": "#475467",
      "ds-reject-bg": "#f0f2f5",
    });
  });

  it("has exactly one theme block", () => {
    expect(css.match(/:root\s*{/g)?.length).toBe(1);
    expect(css).not.toMatch(/data-theme|prefers-color-scheme/);
  });

  it("ink-subtle is below AA on canvas and sunken surfaces, so it is used on white only", () => {
    // Documented in DESIGN_TOKENS.md; if the tokens change and this starts failing, relax the rule.
    expect(contrast(T["ds-ink-subtle"] ?? "", T["ds-canvas"] ?? "")).toBeLessThan(4.5);
    expect(contrast(T["ds-ink-subtle"] ?? "", T["ds-surface-sunken"] ?? "")).toBeLessThan(4.5);
  });

  it.each(TEXT)("text %s on %s is at least 4.5:1", (fg, bg) => {
    expect(contrast(T[fg] ?? "", T[bg] ?? "")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(GRAPHICS)("graphic %s on %s is at least 3:1", (fg, bg) => {
    expect(contrast(T[fg] ?? "", T[bg] ?? "")).toBeGreaterThanOrEqual(3);
  });
});

describe("contrast()", () => {
  it("matches the WCAG reference values", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrast("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
  });
});
