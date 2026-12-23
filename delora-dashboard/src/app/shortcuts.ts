/**
 * Global keyboard shortcuts (I-26). One table drives both the handler and the help dialog (?).
 *
 *   Ctrl/Cmd+K  command palette          ?  this help
 *   g o  Overview    g s  Spectral    g c  Clients    g t  Studio    g b  Benchmarks    g a  Audit
 *   r  choose a run     [ / ]  previous / next round     /  focus the table search
 *   Esc  close the drawer
 *
 * Shortcuts never fire while typing in a text field (input, textarea, select, contentEditable) or
 * in an open list, or while a dialog other than the drawer is open; "g" waits SEQUENCE_MS for its
 * second key.
 *
 * WCAG 2.1.4: single-key shortcuts can be turned off in Settings (stored in localStorage); the
 * palette's Ctrl/Cmd+K, which uses a modifier, stays on.
 */
import { readSetting, writeSetting } from "../lib/storage";

const SINGLE_KEY_SETTING = "shortcuts.singleKey";

export function singleKeyShortcutsEnabled(): boolean {
  return readSetting(SINGLE_KEY_SETTING) !== "off";
}

export function setSingleKeyShortcuts(on: boolean): void {
  writeSetting(SINGLE_KEY_SETTING, on ? "on" : "off");
}

/** The help dialog belongs to the command layer; a button elsewhere asks for it with this event. */
export const SHORTCUTS_HELP_EVENT = "delora:shortcuts-help";

export function showShortcutsHelp(): void {
  window.dispatchEvent(new Event(SHORTCUTS_HELP_EVENT));
}

export const SEQUENCE_MS = 1200;

export type ShortcutAction =
  | { type: "palette" }
  | { type: "help" }
  | { type: "go"; path: string }
  | { type: "run" }
  | { type: "round"; step: -1 | 1 }
  | { type: "search" }
  | { type: "escape" };

export interface ShortcutSpec {
  keys: string[];
  label: string;
  action: ShortcutAction;
}

/** Where "g t" goes: the Studio (I-30); the Detection Lab before it existed. */
export const STUDIO_PATH = "/studio";

export function shortcutTable(hasStudio: boolean): ShortcutSpec[] {
  const studio = hasStudio ? STUDIO_PATH : "/lab";
  return [
    { keys: ["Ctrl", "K"], label: "Open the command palette", action: { type: "palette" } },
    { keys: ["?"], label: "Show keyboard shortcuts", action: { type: "help" } },
    { keys: ["g", "o"], label: "Go to Overview", action: { type: "go", path: "/" } },
    { keys: ["g", "s"], label: "Go to Spectral", action: { type: "go", path: "/spectral" } },
    { keys: ["g", "c"], label: "Go to Clients", action: { type: "go", path: "/clients" } },
    {
      keys: ["g", "t"],
      label: hasStudio ? "Go to Studio" : "Go to Studio (the Detection Lab until I-30)",
      action: { type: "go", path: studio },
    },
    { keys: ["g", "b"], label: "Go to Benchmarks", action: { type: "go", path: "/benchmarks" } },
    { keys: ["g", "a"], label: "Go to Audit log", action: { type: "go", path: "/audit" } },
    { keys: ["g", "m"], label: "Go to Attack monitor", action: { type: "go", path: "/attacks" } },
    { keys: ["r"], label: "Choose a run", action: { type: "run" } },
    { keys: ["["], label: "Previous round", action: { type: "round", step: -1 } },
    { keys: ["]"], label: "Next round", action: { type: "round", step: 1 } },
    { keys: ["/"], label: "Focus the table search", action: { type: "search" } },
    { keys: ["Esc"], label: "Close the drawer", action: { type: "escape" } },
  ];
}

/** True when the key press belongs to a text field and must not trigger a shortcut. */
export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  if (target.tagName === "TEXTAREA" || target.tagName === "SELECT") return true;
  if (target.tagName !== "INPUT") return false;
  const type = (target as HTMLInputElement).type;
  return !["checkbox", "radio", "button", "submit", "reset", "range", "color", "file"].includes(
    type,
  );
}

/** An open list or menu: what is typed there finds an option. */
const inOpenList = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.closest("[role=listbox], [role=menu]") !== null;
/** A closed select: a letter typed there chooses an option that begins with it. */
const isSelect = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  target.getAttribute("role") === "combobox" &&
  !target.matches(RUN_CONTROL_SELECTOR);

export interface KeyLike {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  target: EventTarget | null;
  timeStamp: number;
}

/**
 * A stateful matcher: feed it key events, it returns the action to run (or null). It remembers
 * a pending "g" for SEQUENCE_MS.
 */
export function createShortcutMatcher(hasStudio: () => boolean) {
  let pendingG: number | null = null;
  return (e: KeyLike): ShortcutAction | null => {
    if (isTypingTarget(e.target)) {
      pendingG = null;
      return null;
    }
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
      pendingG = null;
      return { type: "palette" };
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return null;
    if (!singleKeyShortcutsEnabled() || inOpenList(e.target)) {
      pendingG = null;
      return null;
    }
    if (pendingG !== null && e.timeStamp - pendingG <= SEQUENCE_MS) {
      pendingG = null;
      const spec = shortcutTable(hasStudio()).find(
        (s) => s.keys.length === 2 && s.keys[0] === "g" && s.keys[1] === e.key,
      );
      return spec ? spec.action : null;
    }
    pendingG = null;
    switch (e.key) {
      case "g":
        pendingG = e.timeStamp;
        return null;
      case "?":
        return { type: "help" };
      case "r":
        return isSelect(e.target) ? null : { type: "run" };
      case "[":
        return { type: "round", step: -1 };
      case "]":
        return { type: "round", step: 1 };
      case "/":
        return { type: "search" };
      case "Escape":
        return { type: "escape" };
      default:
        return null;
    }
  };
}

/** The element "r" opens: the run control in the top bar. */
export const RUN_CONTROL_SELECTOR = "[data-run-control]";
/** The element "/" focuses: the page's table search box. */
export const TABLE_SEARCH_SELECTOR = "[data-table-search]";
