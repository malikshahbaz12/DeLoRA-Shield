/**
 * Reading a chart's values one position at a time: the position under the pointer, or, from the
 * keyboard, Left and Right (Home and End jump). The chart shows a readout for the position.
 */
import { useState, type KeyboardEvent, type PointerEvent } from "react";

export function useCursor(xs: readonly number[]) {
  const [shown, setShown] = useState<number | null>(null);
  const current = shown !== null && shown < xs.length ? shown : null;
  const nearest = (x: number) =>
    xs.reduce((best, v, i) => (Math.abs(v - x) < Math.abs((xs[best] ?? 0) - x) ? i : best), 0);
  return {
    shown: current,
    props: {
      tabIndex: 0,
      onPointerMove: (e: PointerEvent<HTMLElement>) => {
        if (xs.length === 0) return;
        setShown(nearest(e.clientX - e.currentTarget.getBoundingClientRect().left));
      },
      onPointerLeave: () => {
        setShown(null);
      },
      onBlur: () => {
        setShown(null);
      },
      onKeyDown: (e: KeyboardEvent<HTMLElement>) => {
        if (xs.length === 0) return;
        const last = xs.length - 1;
        if (e.key === "ArrowRight") setShown(current === null ? 0 : Math.min(last, current + 1));
        else if (e.key === "ArrowLeft")
          setShown(current === null ? last : Math.max(0, current - 1));
        else if (e.key === "Home") setShown(0);
        else if (e.key === "End") setShown(last);
        else if (e.key === "Escape" && current !== null) setShown(null);
        else return;
        e.preventDefault();
      },
    },
  };
}
