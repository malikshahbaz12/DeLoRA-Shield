/**
 * "Last viewed" memory per page (I-26): each page remembers the experiment, round and client (and
 * the lab job and Studio tab) it last showed, in localStorage. Coming back to a page through the nav, a shortcut
 * or the command palette returns you to the same client when the experiment and round still
 * match; landing on a page whose URL names nothing restores the whole remembered view.
 */
import { useEffect } from "react";
import { useLocation } from "react-router";

import { readSetting, writeSetting } from "../lib/storage";

/** Query keys that make up a page's "view". exp and round are shared across pages. */
export const VIEW_KEYS = ["exp", "round", "client", "job", "mode"] as const;
const SHARED = ["exp", "round"] as const;

const key = (pathname: string) => `lastViewed.${pathname}`;

export function readLastViewed(pathname: string): URLSearchParams | null {
  const raw = readSetting(key(pathname));
  if (raw === null) return null;
  const params = new URLSearchParams(raw);
  return params.toString() === "" ? null : params;
}

export function rememberView(pathname: string, search: string): void {
  const from = new URLSearchParams(search);
  const keep = new URLSearchParams();
  for (const k of VIEW_KEYS) {
    const v = from.get(k);
    if (v !== null) keep.set(k, v);
  }
  if (keep.toString() !== "") writeSetting(key(pathname), keep.toString());
}

/**
 * The search string to open `pathname` with, coming from a page whose search is `current`: the
 * current experiment and round carry over, and the page's remembered client or job is added back
 * when that memory is for the same experiment and round. With no current selection the whole
 * memory is used.
 */
export function searchFor(pathname: string, current: string): string {
  const now = new URLSearchParams(current);
  const memory = readLastViewed(pathname);
  const out = new URLSearchParams();
  for (const k of SHARED) {
    const v = now.get(k);
    if (v !== null) out.set(k, v);
  }
  if (memory !== null) {
    const sameRun = SHARED.every((k) => now.get(k) === null || now.get(k) === memory.get(k));
    if (sameRun) {
      for (const k of VIEW_KEYS) {
        const v = memory.get(k);
        if (v !== null && out.get(k) === null) out.set(k, v);
      }
    }
  }
  const s = out.toString();
  return s === "" ? "" : `?${s}`;
}

/**
 * The URL to restore when `pathname` is opened with no experiment in its search and the page has
 * a remembered view that adds to the URL; null otherwise. What the URL names is kept: memory only
 * fills in what is missing, so a link to a tab or a job opens that one, not the last one seen.
 */
export function restoreTarget(pathname: string, search: string): string | null {
  const params = new URLSearchParams(search);
  if (params.get("exp") !== null) return null;
  const memory = readLastViewed(pathname);
  if (memory === null) return null;
  // Restoring must add something: a memory the URL already holds (e.g. only mode=quick) would
  // navigate to the same URL again and again.
  if ([...memory.keys()].every((k) => params.has(k))) return null;
  for (const [k, v] of params) memory.set(k, v);
  return `${pathname}?${memory.toString()}`;
}

/**
 * Mounted once in the Layout: records each page's view as it changes, and returns the URL to
 * restore when a page is opened with no run in its URL. The Layout renders a <Navigate> to it
 * before the shell mounts, so the default-run selection never races the restore.
 */
export function useLastViewedMemory(): string | null {
  const { pathname, search } = useLocation();
  const target = restoreTarget(pathname, search);
  useEffect(() => {
    if (target === null) rememberView(pathname, search);
  }, [pathname, search, target]);
  return target;
}
