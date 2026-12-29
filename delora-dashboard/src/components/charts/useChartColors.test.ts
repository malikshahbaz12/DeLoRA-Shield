/** The colours of a drawing follow the reader's contrast theme, also while the page is open. */
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useChartColors } from "./useChartColors";

afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute("style");
});

describe("useChartColors()", () => {
  it("reads the colours again when high contrast is switched on", () => {
    const listeners: (() => void)[] = [];
    const mq = {
      matches: false,
      addEventListener: (_: string, on: () => void) => listeners.push(on),
      removeEventListener: vi.fn(),
    };
    vi.stubGlobal("matchMedia", () => mq);
    const { style } = document.documentElement;
    style.setProperty("--ds-ink", "#0b1836");
    const { result } = renderHook(() => useChartColors());
    expect([result.current.forced, result.current.text]).toEqual([false, "#0b1836"]);

    style.setProperty("--ds-ink", "#ffffff");
    act(() => {
      mq.matches = true;
      listeners.forEach((on) => {
        on();
      });
    });
    expect([result.current.forced, result.current.text]).toEqual([true, "#ffffff"]);
  });
});
