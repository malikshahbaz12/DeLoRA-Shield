import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { prefersReducedMotion, useReducedMotion } from "./motion";

/** A media query whose answer the test can change, as the system setting does. */
function setting(matches: boolean) {
  const listeners = new Set<() => void>();
  const mq = {
    matches,
    addEventListener: (_: string, f: () => void) => listeners.add(f),
    removeEventListener: (_: string, f: () => void) => listeners.delete(f),
  };
  vi.stubGlobal("matchMedia", (q: string) => {
    expect(q).toBe("(prefers-reduced-motion: reduce)");
    return mq;
  });
  return {
    listeners,
    change: (to: boolean) => {
      mq.matches = to;
      listeners.forEach((f) => {
        f();
      });
    },
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("reduced motion", () => {
  it("is off where the browser cannot say", () => {
    vi.stubGlobal("matchMedia", undefined);
    expect(prefersReducedMotion()).toBe(false);
    expect(renderHook(() => useReducedMotion()).result.current).toBe(false);
  });

  it("follows the setting while the page is open, and stops listening afterwards", () => {
    const s = setting(true);
    expect(prefersReducedMotion()).toBe(true);
    const hook = renderHook(() => useReducedMotion());
    expect(hook.result.current).toBe(true);
    act(() => {
      s.change(false);
    });
    expect(hook.result.current).toBe(false);
    hook.unmount();
    expect(s.listeners.size).toBe(0);
  });
});
