/**
 * Whether the reader has paused live updates (the button beside "Live" in the top bar). Queries
 * that poll read it when they plan their next poll; EventsProvider sets it, and refetches
 * everything when the reader continues.
 */
let paused = false;

export function setLivePaused(value: boolean): void {
  paused = value;
}

/** For `refetchInterval`: the poll stands still while live updates are paused. */
export function pollEvery(ms: number): () => number | false {
  return () => (paused ? false : ms);
}
