/**
 * WCAG 2.2 contrast for every text-on-background and graphic-on-background token pair, both
 * themes (I-17). Text must reach 4.5:1; graphics (verdict marks, chart marks, 3D shapes) and the
 * focus ring 3:1. Values are read from tokens.css itself, so the test follows any token change.
 */
import { describe, expect, it } from "vitest";

import css from "./tokens.css?raw";

type Theme = "light" | "dark";

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`no ${selector} block in tokens.css`);
  const body = css.slice(start, css.indexOf("}", start));
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/--(ds-[a-z-]+):\s*(#[0-9a-f]{6})/gi)) {
    if (m[1] !== undefined && m[2] !== undefined) out[m[1]] = m[2];
  }
  return out;
}

const THEMES: Record<Theme, Record<string, string>> = {
  light: block(":root"),
  dark: block('[data-theme="dark"]'),
};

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

const TEXT: [string, string][] = [
  ["ds-text", "ds-bg"],
  ["ds-text", "ds-surface"],
  ["ds-text", "ds-surface-muted"],
  ["ds-text-muted", "ds-bg"],
  ["ds-text-muted", "ds-surface"],
  ["ds-text-muted", "ds-surface-muted"],
  ["ds-accent", "ds-bg"],
  ["ds-accent", "ds-surface"],
  ["ds-surface", "ds-accent"],
  ["ds-allow", "ds-allow-bg"],
  ["ds-quarantine", "ds-quarantine-bg"],
  ["ds-block", "ds-block-bg"],
  ["ds-reject", "ds-reject-bg"],
  ["ds-text", "ds-quarantine-bg"],
  ["ds-block", "ds-surface"],
  ["ds-simulated", "ds-surface"],
  ["ds-simulated", "ds-bg"],
];

const GRAPHICS: [string, string][] = [
  ["ds-accent", "ds-bg"],
  ["ds-accent", "ds-surface"],
  ["ds-allow", "ds-surface"],
  ["ds-quarantine", "ds-surface"],
  ["ds-block", "ds-surface"],
  ["ds-reject", "ds-surface"],
  ["ds-simulated", "ds-surface"],
];

describe.each(["light", "dark"] as const)("%s theme", (theme) => {
  const t = THEMES[theme];

  it("defines every token", () => {
    for (const [fg, bg] of [...TEXT, ...GRAPHICS]) {
      expect(t[fg], `${theme} ${fg}`).toBeDefined();
      expect(t[bg], `${theme} ${bg}`).toBeDefined();
    }
  });

  it.each(TEXT)("text %s on %s is at least 4.5:1", (fg, bg) => {
    expect(contrast(t[fg] ?? "", t[bg] ?? "")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(GRAPHICS)("graphic %s on %s is at least 3:1", (fg, bg) => {
    expect(contrast(t[fg] ?? "", t[bg] ?? "")).toBeGreaterThanOrEqual(3);
  });
});

describe("contrast()", () => {
  it("matches the WCAG reference values", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrast("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
  });
});
