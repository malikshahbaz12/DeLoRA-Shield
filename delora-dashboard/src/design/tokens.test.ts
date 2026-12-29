/**
 * WCAG 2.2 contrast for every text-on-background and graphic-on-background token pair of the one
 * theme (I-25). Text must reach 4.5:1; graphics (verdict marks, chart marks, 3D shapes, the focus
 * ring) 3:1. Values are read from tokens.css itself, so the test follows any token change.
 */
import { describe, expect, it, vi } from "vitest";

import { COLOUR_GROUPS, contrast, tokenValue } from "./tokens";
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

const SURFACES = ["ds-canvas", "ds-surface", "ds-surface-sunken"] as const;

const TEXT: [string, string][] = [
  ...SURFACES.map((s): [string, string] => ["ds-ink", s]),
  ...SURFACES.map((s): [string, string] => ["ds-ink-muted", s]),
  ...SURFACES.map((s): [string, string] => ["ds-ink-subtle", s]),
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
  ["ds-surface", "ds-ink"], // the tooltip's text
  ["ds-border-strong", "ds-ink"], // the names of the lines in a provenance tooltip
];

const GRAPHICS: [string, string][] = [
  ...SURFACES.map((s): [string, string] => ["ds-accent", s]), // focus ring, selection
  ...(["ds-allow", "ds-quarantine", "ds-block", "ds-reject"] as const).flatMap((v) =>
    (["ds-surface", "ds-canvas"] as const).map((s): [string, string] => [v, s]),
  ),
  ...(["allow", "quarantine", "block", "reject"] as const).map((v): [string, string] => [
    `ds-${v}-mark`,
    "ds-surface",
  ]),
  ["ds-ink-muted", "ds-surface"], // chart axes
  ["ds-ink-subtle", "ds-surface"], // outlines of inputs, selects and switches (WCAG 1.4.11)
];

describe("single theme tokens", () => {
  it("defines every token with its exact value (docs/ui/DESIGN_TOKENS.md)", () => {
    expect(T).toEqual({
      "ds-canvas": "#f7f8fa",
      "ds-surface": "#ffffff",
      "ds-surface-sunken": "#f3f5f8",
      "ds-border": "#e3e7ed",
      "ds-border-strong": "#afbac9",
      "ds-ink": "#0b1836",
      "ds-ink-muted": "#465064",
      "ds-ink-subtle": "#667085",
      "ds-accent": "#1550c8",
      "ds-accent-hover": "#0f3f9f",
      "ds-accent-weak": "#eaf1fe",
      "ds-allow": "#0b7a5b",
      "ds-allow-bg": "#e6f5ef",
      "ds-quarantine": "#995c00",
      "ds-quarantine-bg": "#fef3dc",
      "ds-block": "#a20b2c",
      "ds-block-bg": "#fdecee",
      "ds-reject": "#4c566a",
      "ds-reject-bg": "#eff1f5",
      "ds-allow-mark": "#16a37a",
      "ds-quarantine-mark": "#d97b00",
      "ds-block-mark": "#d92d45",
      "ds-reject-mark": "#667085",
      "ds-placeholder": "#d5dbe4",
    });
  });

  it("a placeholder can be seen on a panel, also at the pale end of its breath", () => {
    const [grey, panel] = [T["ds-placeholder"] ?? "", T["ds-surface"] ?? ""];
    expect(contrast(grey, panel)).toBeGreaterThan(1.35);
    // Tailwind's `pulse` goes down to half the opacity: half the colour, half the white below it.
    const pale = [1, 3, 5].map((i) =>
      Math.round((parseInt(grey.slice(i, i + 2), 16) + 255) / 2).toString(16),
    );
    expect(contrast(`#${pale.join("")}`, panel)).toBeGreaterThan(1.15);
  });

  it("reduced motion takes movements away instead of shortening them", () => {
    const rule = css.slice(css.indexOf("(prefers-reduced-motion: reduce)"));
    expect(rule).toContain("animation: none !important");
    expect(rule).toContain("transition: none !important");
    expect(css).not.toContain("0.01ms");
  });

  it("the design reference lists every token", () => {
    const listed = COLOUR_GROUPS.flatMap((g) => g.tokens.flatMap((t) => [t.name, t.on ?? t.name]));
    expect([...new Set(listed)].map((n) => `ds-${n}`).sort()).toEqual(Object.keys(T).sort());
  });

  it("has exactly one theme block", () => {
    expect(css.match(/:root\s*{/g)?.length).toBe(1);
    expect(css).not.toMatch(/data-theme|prefers-color-scheme/);
  });

  it("the frame gives new values only to names that exist, and every text on it reads", () => {
    const body = css.slice(css.indexOf("@utility frame {"));
    const F = Object.fromEntries(
      [...body.slice(0, body.indexOf("}")).matchAll(/--(ds-[a-z-]+):\s*(#[0-9a-f]{6})/gi)].map(
        (m) => [m[1] ?? "", m[2] ?? ""],
      ),
    );
    expect(Object.keys(F).filter((k) => !(k in T))).toEqual([]);
    for (const text of ["ds-ink", "ds-ink-muted", "ds-ink-subtle", "ds-accent"])
      for (const ground of ["ds-surface", "ds-surface-sunken"])
        expect(contrast(F[text] ?? "", F[ground] ?? ""), `${text} on ${ground}`).toBeGreaterThan(
          4.5,
        );
    expect(contrast(F["ds-surface"] ?? "", T["ds-canvas"] ?? "")).toBeGreaterThan(4.5);
  });

  it("high contrast gives every colour name one of the system's colours", () => {
    const forced = css.slice(css.lastIndexOf("@media (forced-colors: active)"));
    const block = forced.slice(0, forced.indexOf("}"));
    const S = Object.fromEntries(
      [...block.matchAll(/--(ds-[a-z-]+):\s*(\w+);/g)].map((m) => [m[1] ?? "", m[2] ?? ""]),
    );
    expect(Object.keys(S).sort()).toEqual(Object.keys(T).sort());
    const system = ["Canvas", "CanvasText", "GrayText", "Highlight"];
    expect(Object.values(S).filter((v) => !system.includes(v))).toEqual([]);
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

describe("tokenValue()", () => {
  it("reads a colour of the reader's system as digits, and leaves nothing in the page", () => {
    const real = window.getComputedStyle.bind(window);
    // jsdom does not know the system's colours: this is what a browser answers.
    const spy = vi.spyOn(window, "getComputedStyle").mockImplementation((el, pseudo) => {
      const style = real(el, pseudo);
      return (el as HTMLElement).style.color.toLowerCase() === "canvastext"
        ? ({ color: "rgb(255, 250, 9)" } as CSSStyleDeclaration)
        : style;
    });
    const { style } = document.documentElement;
    style.setProperty("--ds-word", "CanvasText");
    const before = document.body.childElementCount;
    expect(tokenValue("--ds-word")).toBe("#fffa09");
    expect(document.body.childElementCount).toBe(before);
    style.removeProperty("--ds-word");
    spy.mockRestore();
  });

  it("gives six digits also where the production build shortened the colour", () => {
    const { style } = document.documentElement;
    style.setProperty("--ds-short", "#FFF");
    style.setProperty("--ds-long", "#1d4ed8");
    expect(tokenValue("--ds-short")).toBe("#FFFFFF");
    expect(tokenValue("--ds-long")).toBe("#1d4ed8");
    expect(contrast(tokenValue("--ds-short"), "#000000")).toBeCloseTo(21, 5);
    expect(tokenValue("--ds-unknown")).toBe("");
    style.removeProperty("--ds-short");
    style.removeProperty("--ds-long");
  });
});
