import { useEffect, useState, type RefObject } from "react";

/** Where the notices rest: px above the lower edge of the window. */
const REST = 16;
const GAP = 12;

/** The place for `stack` in px above the lower edge: at rest, or above the focused control when it
 * would lie over most of it (WCAG 2.4.11). `shown` changes when a notice comes or goes. */
export function useClearOfFocus(stack: RefObject<HTMLElement | null>, shown: unknown): number {
  const [bottom, setBottom] = useState(REST);
  useEffect(() => {
    let frame = 0;
    const place = () => {
      const own = stack.current?.getBoundingClientRect();
      const at = document.activeElement;
      if (!own || !at || stack.current?.contains(at)) return; // it does not run from the reader
      const control = at.getBoundingClientRect();
      const floor = window.innerHeight - REST;
      const wide = Math.min(control.right, own.right) - Math.max(control.left, own.left);
      const high = Math.min(control.bottom, floor) - Math.max(control.top, floor - own.height);
      const covered = Math.max(0, wide) * Math.max(0, high);
      const highest = window.innerHeight - own.height - GAP;
      setBottom(
        covered > (control.width * control.height) / 2
          ? Math.min(window.innerHeight - control.top + GAP, highest)
          : REST,
      );
    };
    // One frame later: the browser scrolls a control into view after it has given it the focus.
    const soon = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    soon();
    document.addEventListener("focusin", soon);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("focusin", soon);
    };
  }, [stack, shown]);
  return bottom;
}
