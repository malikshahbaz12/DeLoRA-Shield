/**
 * The reader's "reduced motion" setting, for movement that a stylesheet does not control: tiles
 * that change place, the highlight of a new event, the glide of the 3D camera. Everything else is
 * switched off by one rule in tokens.css.
 */
import { useEffect, useState } from "react";

/** matchMedia is missing in some environments (jsdom, old embedded browsers). */
function query(): MediaQueryList | undefined {
  return (window as Partial<Window>).matchMedia?.("(prefers-reduced-motion: reduce)");
}

export function prefersReducedMotion(): boolean {
  return query()?.matches === true;
}

/** The same, and it follows a change of the setting while the page is open. */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    const mq = query();
    if (!mq) return;
    const on = () => {
      setReduced(mq.matches);
    };
    mq.addEventListener("change", on);
    return () => {
      mq.removeEventListener("change", on);
    };
  }, []);
  return reduced;
}
