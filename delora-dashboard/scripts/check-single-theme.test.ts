import { describe, expect, it } from "vitest";

import { isPurple, violations } from "./check-single-theme.js";

describe("check-single-theme", () => {
  it("flags purple hex values and accepts the token palette", () => {
    for (const hex of ["#7c3aed", "#A78BFA", "#9333ea", "#c026d3", "#a0f"]) {
      expect(isPurple(hex), hex).toBe(true);
    }
    for (const hex of ["#1d4ed8", "#1e40af", "#e8eefc", "#141a23", "#b42318", "#475467", "#fff"]) {
      expect(isPurple(hex), hex).toBe(false);
    }
  });

  it("flags colour blends, dark variants and theme attributes", () => {
    expect(violations('<div className="bg-linear-to-r from-x" />')).not.toEqual([]);
    expect(violations("background: linear-gradient(red, blue);")).not.toEqual([]);
    expect(violations('<div className="dark:bg-surface" />')).not.toEqual([]);
    expect(violations('<html data-theme="dark">')).not.toEqual([]);
    expect(violations("@media (prefers-color-scheme: dark) {}")).not.toEqual([]);
    expect(violations("color: purple;")).not.toEqual([]);
  });

  it("flags glass and glow", () => {
    expect(violations('<div className="backdrop-blur-md" />')).not.toEqual([]);
    expect(violations('<div className="drop-shadow-lg" />')).not.toEqual([]);
    expect(violations('<div className="blur-2xl" />')).not.toEqual([]);
  });

  it("flags the look of a generated page: AI icons, emoji, badges and marketing words", () => {
    for (const line of [
      'import { Sparkles } from "lucide-react";',
      'import { WandSparkles } from "lucide-react";',
      "<Bot aria-hidden />",
      "<BrainCircuit />",
      "<h1>Welcome \u{1F680}</h1>",
      "<span>AI-powered detection</span>",
      "<p>Powered by AI</p>",
      "<p>A seamless, cutting-edge firewall</p>",
    ]) {
      expect(violations(line), line).not.toEqual([]);
    }
  });

  it("does not flag ordinary code", () => {
    expect(
      violations('<div className="bg-surface text-ink-muted hover:bg-surface-sunken" />'),
    ).toEqual([]);
    expect(violations("const darkness = 1; // not a variant")).toEqual([]);
    expect(violations("both.bottom; // robots, wander, onBlur, ⌘K, →, ©")).toEqual([]);
  });
});
