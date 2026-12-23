/** The pages that show one scenario, session or comparison of the Studio. */
export type StudioPageKind = "scenario" | "session" | "comparison";

const PAGE = /^\/studio\/(scenario|session|comparison)s\/([^/]+)\/?$/;

/** What the page at `pathname` shows, or null on every other page. */
export function studioPage(pathname: string): { kind: StudioPageKind; id: string } | null {
  const m = PAGE.exec(pathname);
  return m === null ? null : { kind: m[1] as StudioPageKind, id: decodeURIComponent(m[2] ?? "") };
}

/**
 * The round of a session that is on screen: the one ?view= names, or the newest. A session page
 * without ?view= follows its session.
 */
export function viewedRound(
  items: readonly { round_index: number }[],
  view: string | null,
): { view: number | null; latest: number | null } {
  const latest = items.at(-1)?.round_index ?? null;
  const pinned = view !== null && items.some((r) => String(r.round_index) === view);
  return { view: pinned ? Number(view) : latest, latest };
}
