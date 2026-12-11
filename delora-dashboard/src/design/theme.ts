/**
 * Light/dark theme. Default light; the choice persists in localStorage (wrapped, see storage.ts)
 * and is applied as data-theme on <html>, which switches every --ds-* token.
 */
import { useCallback, useSyncExternalStore } from "react";

import { readSetting, writeSetting } from "../lib/storage";

export type Theme = "light" | "dark";
const KEY = "theme";
const listeners = new Set<() => void>();

export function storedTheme(): Theme {
  return readSetting(KEY) === "dark" ? "dark" : "light";
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

export function setTheme(theme: Theme): void {
  writeSetting(KEY, theme);
  applyTheme(theme);
  listeners.forEach((l) => {
    l();
  });
}

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useTheme(): [Theme, () => void] {
  const theme = useSyncExternalStore(subscribe, currentTheme, (): Theme => "light");
  const toggle = useCallback(() => {
    setTheme(theme === "dark" ? "light" : "dark");
  }, [theme]);
  return [theme, toggle];
}

/** Read a token's current value, e.g. tokenValue("--ds-allow") (charts and 3D need real colours). */
export function tokenValue(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
