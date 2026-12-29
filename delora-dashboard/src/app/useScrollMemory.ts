/**
 * Where the reader was on each page. A page opened from a link begins at its top; Back, Forward and
 * a reload return to the place. Another round, tab or open client is still the same page: nothing
 * moves then. The browser's own memory does not work here, because it returns before the page has
 * its data and its height.
 */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { NavigationType, useLocation, useNavigationType } from "react-router";

const STORE = "delora.scroll";
/** So many entries of the history are kept over a reload. */
const KEPT = 50;
/** The place is held until the page has kept its height for so long, and never longer than … */
const QUIET_MS = 1000;
const GIVE_UP_MS = 10_000;

function readPlaces(): Map<string, number> {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(STORE) ?? "[]") as [string, number][];
    return new Map(saved);
  } catch {
    return new Map();
  }
}

function writePlaces(places: Map<string, number>) {
  try {
    window.sessionStorage.setItem(STORE, JSON.stringify([...places].slice(-KEPT)));
  } catch {
    // Storage unavailable: a reload begins at the top.
  }
}

/** Whether the browser came to this document by a reload or through its history. */
const cameBack = () => {
  const [entry] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
  return entry?.type === "reload" || entry?.type === "back_forward";
};

/**
 * Hold the page at `place` while its data arrives and it grows. Ends when the page is quiet, or at
 * once when the reader does anything. Returns the way to stop it.
 */
function holdAt(place: number, onEnd: () => void): () => void {
  const page = document.documentElement;
  let height = 0;
  let put = 0;
  let quiet = 0;
  const go = () => {
    height = page.scrollHeight;
    window.scrollTo(0, place);
    put = window.scrollY;
    window.clearTimeout(quiet);
    if (Math.abs(put - place) <= 1) quiet = window.setTimeout(end, QUIET_MS);
  };
  // Dragging the scroll bar gives no other sign than a movement without a change of the page.
  const moved = () => {
    if (page.scrollHeight === height && Math.abs(window.scrollY - put) > 2) end();
  };
  const acts = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
  const grows = new ResizeObserver(go);
  const limit = window.setTimeout(end, GIVE_UP_MS);
  function stop() {
    grows.disconnect();
    window.clearTimeout(quiet);
    window.clearTimeout(limit);
    window.removeEventListener("scroll", moved);
    for (const act of acts) window.removeEventListener(act, end, true);
  }
  function end() {
    stop();
    onEnd();
  }
  go();
  grows.observe(document.body);
  window.addEventListener("scroll", moved, { passive: true });
  for (const act of acts) window.addEventListener(act, end, { capture: true, passive: true });
  return stop;
}

export function useScrollMemory(): void {
  const { key, pathname } = useLocation();
  const type = useNavigationType();
  const [places] = useState(readPlaces);
  const open = useRef<{ entry: string; pathname: string } | null>(null);
  const stop = useRef<(() => void) | null>(null);

  useEffect(() => {
    const own = window.history.scrollRestoration;
    window.history.scrollRestoration = "manual";
    const note = () => {
      // While a place is being held, the half-grown page is not where the reader wants to be.
      if (open.current !== null && stop.current === null)
        places.set(open.current.entry, window.scrollY);
    };
    const keep = () => {
      writePlaces(places);
    };
    window.addEventListener("scroll", note, { passive: true });
    window.addEventListener("pagehide", keep);
    return () => {
      window.history.scrollRestoration = own;
      window.removeEventListener("scroll", note);
      window.removeEventListener("pagehide", keep);
      stop.current?.();
      stop.current = null;
    };
  }, [places]);

  useLayoutEffect(() => {
    const before = open.current;
    // A browser that opens a new document in the same tab may give its entry the same key.
    const entry = `${key} ${pathname}`;
    open.current = { entry, pathname };
    if (before?.pathname === pathname) {
      if (before.entry !== entry) places.set(entry, places.get(before.entry) ?? window.scrollY);
      return;
    }
    stop.current?.();
    stop.current = null;
    const back = type === NavigationType.Pop && (before !== null || cameBack());
    const place = back ? (places.get(entry) ?? 0) : 0;
    if (place > 0) {
      stop.current = holdAt(place, () => {
        stop.current = null;
        if (open.current !== null) places.set(open.current.entry, window.scrollY);
      });
    } else if (window.scrollY !== 0) window.scrollTo(0, 0);
  }, [key, pathname, type, places]);
}
