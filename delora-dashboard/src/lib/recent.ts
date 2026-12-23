/**
 * What was open last in this tab, the newest first, for the command palette: runs, clients and
 * Studio sessions. It is kept in the tab's own storage and forgotten at sign-in and sign-out, so
 * the next person at a shared computer does not see it.
 */
export type Recent =
  | { kind: "run"; exp: string }
  | { kind: "client"; exp: string; round: string; client: string }
  | { kind: "session"; session: string; name: string };

export const MAX_RECENT = 6;
const KEY = "delora.recent";

const FIELDS: Record<Recent["kind"], readonly string[]> = {
  run: ["exp"],
  client: ["exp", "round", "client"],
  session: ["session", "name"],
};

function isRecent(v: unknown): v is Recent {
  if (typeof v !== "object" || v === null) return false;
  const item = v as Record<string, unknown>;
  const fields = FIELDS[item.kind as Recent["kind"]] as readonly string[] | undefined;
  return fields?.every((f) => typeof item[f] === "string") ?? false;
}

/** The same thing has the same key, whatever its name is by now. */
export function recentKey(r: Recent): string {
  if (r.kind === "run") return `run:${r.exp}`;
  if (r.kind === "session") return `session:${r.session}`;
  return `client:${r.exp}/${r.round}/${r.client}`;
}

export function readRecent(): Recent[] {
  try {
    const v: unknown = JSON.parse(window.sessionStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) && v.every(isRecent) ? v : [];
  } catch {
    return []; // no storage, or not ours
  }
}

export function remember(item: Recent): void {
  const others = readRecent().filter((r) => recentKey(r) !== recentKey(item));
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify([item, ...others].slice(0, MAX_RECENT)));
  } catch {
    // Storage unavailable: the palette simply has no recent items.
  }
}

export function forgetRecent(): void {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    // Storage unavailable: there is nothing to forget.
  }
}
