/**
 * The name of the open page: in the browser's tab, its history and bookmarks, and for the line that
 * tells a screen reader that the page changed (components/shell/PageAnnouncer.tsx). PageHeader sets
 * it for every page that has one.
 */
import { useEffect, useSyncExternalStore } from "react";
import { useLocation } from "react-router";

const PROJECT = "DeLoRA-Shield";

interface PageName {
  /** The path that the name belongs to: right after a change of page it is still the old one. */
  path: string;
  name: string;
}

let current: PageName = { path: "", name: "" };
const listeners = new Set<() => void>();

export function usePageTitle(name: string): void {
  const { pathname } = useLocation();
  useEffect(() => {
    document.title = `${name} | ${PROJECT}`;
    current = { path: pathname, name };
    for (const tell of listeners) tell();
  }, [name, pathname]);
}

function listen(tell: () => void) {
  listeners.add(tell);
  return () => {
    listeners.delete(tell);
  };
}

export function usePageName(): PageName {
  return useSyncExternalStore(listen, () => current);
}
