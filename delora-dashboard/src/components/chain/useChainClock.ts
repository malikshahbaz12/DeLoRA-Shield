/**
 * The time by the chain's clock, in ms, again every second. It ticks only while something counts
 * down, and stands still while the reader has paused live updates.
 */
import { useEffect, useState } from "react";

import { useLiveEvents } from "../../app/EventsProvider";
import { chainTime, type Bridge } from "./ledger";

const TICK_MS = 1000;

export function useChainClock(bridge: Bridge | null | undefined, ticking: boolean): number {
  const { paused } = useLiveEvents();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!ticking || paused) return;
    const read = () => {
      setNow(Date.now());
    };
    read();
    const timer = window.setInterval(read, TICK_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [ticking, paused]);
  return chainTime(now, bridge);
}
