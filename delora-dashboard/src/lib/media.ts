/** Settings of the reader's system that a stylesheet alone cannot follow. */
import { useEffect, useState } from "react";

/** matchMedia is missing in some environments (jsdom, old embedded browsers). */
export function mediaQuery(query: string): MediaQueryList | undefined {
  return (window as Partial<Window>).matchMedia?.(query);
}

/** Whether the query holds, also after a change while the page is open. */
export function useMedia(query: string): boolean {
  const [holds, setHolds] = useState(() => mediaQuery(query)?.matches === true);
  useEffect(() => {
    const mq = mediaQuery(query);
    if (!mq) return;
    const on = () => {
      setHolds(mq.matches);
    };
    on();
    mq.addEventListener("change", on);
    return () => {
      mq.removeEventListener("change", on);
    };
  }, [query]);
  return holds;
}
