/**
 * Row height of the tables, chosen once in Settings (stored in this browser as "delora.density").
 * Until somebody chooses, each table keeps the height its page was designed with. A choice also
 * changes the tables whose view is already stored; their hidden columns and widths stay.
 */
import type { Density } from "../design/primitives/DataTable";
import { readSetting, settingKeys, writeSetting } from "./storage";

const KEY = "density";
const TABLES = "table.";

export function chosenRowHeight(): Density | null {
  const v = readSetting(KEY);
  return v === "comfortable" || v === "compact" ? v : null;
}

/** The chosen height, or the one the page was designed with. */
export function rowHeight(designed: Density = "comfortable"): Density {
  return chosenRowHeight() ?? designed;
}

export function setRowHeight(density: Density): void {
  writeSetting(KEY, density);
  for (const key of settingKeys(TABLES)) {
    try {
      const view: unknown = JSON.parse(readSetting(key) ?? "");
      if (typeof view === "object" && view !== null)
        writeSetting(key, JSON.stringify({ ...view, density }));
    } catch {
      // Not a stored view: useTableView ignores it as well.
    }
  }
}
