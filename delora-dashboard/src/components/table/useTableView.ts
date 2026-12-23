/**
 * Per-page table view state (I-26): density, hidden columns, column widths, and named saved
 * views (a filter set plus a column set). Density, hidden columns and widths stay in this browser
 * (localStorage "delora.table.<page>"). Saved views: in local mode in localStorage
 * ("delora.views.<page>"); in server mode in the signed-in user's profile (GET/PUT
 * /me/preferences, `views.<page>`), so they follow the user to any browser (I-33). Saving needs
 * the Analyst role there.
 *
 * Filters stay in the URL (shareable); a saved view records the page's filter params and restores
 * them by replacing those params.
 */
import { useCallback, useState } from "react";

import { useCan, useMe, usePreferences, useSavePreferences } from "../../api/account";
import { useSearchParams } from "react-router";

import type { ColumnSizing, Density } from "../../design/primitives/DataTable";
import { rowHeight } from "../../lib/rowHeight";
import { readSetting, writeSetting } from "../../lib/storage";

export interface SavedView {
  name: string;
  filters: Record<string, string>;
  hidden: string[];
  density: Density;
  sizing: ColumnSizing;
}

interface TableState {
  density: Density;
  hidden: string[];
  sizing: ColumnSizing;
}

const DEFAULT_STATE: TableState = { density: "comfortable", hidden: [], sizing: {} };
export const MAX_VIEW_NAME = 40;

function parse<T>(raw: string | null, fallback: T, valid: (v: unknown) => v is T): T {
  if (raw === null) return fallback;
  try {
    const v: unknown = JSON.parse(raw);
    return valid(v) ? v : fallback;
  } catch {
    return fallback;
  }
}

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

function isState(v: unknown): v is TableState {
  return (
    isRecord(v) &&
    (v.density === "comfortable" || v.density === "compact") &&
    Array.isArray(v.hidden) &&
    isRecord(v.sizing)
  );
}

function isViews(v: unknown): v is SavedView[] {
  return (
    Array.isArray(v) &&
    v.every((x) => isRecord(x) && typeof x.name === "string" && isRecord(x.filters) && isState(x))
  );
}

export function readViews(page: string): SavedView[] {
  return parse(readSetting(`views.${page}`), [], isViews);
}

export function useTableView(
  page: string,
  filterKeys: readonly string[],
  defaultDensity: Density = "comfortable",
) {
  const [params, setParams] = useSearchParams();
  const [state, setState] = useState<TableState>(() =>
    parse(
      readSetting(`table.${page}`),
      { ...DEFAULT_STATE, density: rowHeight(defaultDensity) },
      isState,
    ),
  );
  const [localViews, setLocalViews] = useState<SavedView[]>(() => readViews(page));
  const me = useMe();
  const can = useCan();
  const server = me.data?.auth === "session" && me.data.user !== null;
  const prefs = usePreferences(server);
  const savePrefs = useSavePreferences();
  const stored: unknown = prefs.data?.views?.[page];
  const views = server ? (isViews(stored) ? stored : []) : localViews;
  const canSave = !server || can("putPreferences");

  const update = useCallback(
    (patch: Partial<TableState>) => {
      setState((prev) => {
        const next = { ...prev, ...patch };
        writeSetting(`table.${page}`, JSON.stringify(next));
        return next;
      });
    },
    [page],
  );
  const storeViews = useCallback(
    (next: SavedView[]) => {
      if (server) {
        const current = prefs.data ?? { views: {} };
        savePrefs.mutate({ ...current, views: { ...(current.views ?? {}), [page]: next } });
        return;
      }
      setLocalViews(next);
      writeSetting(`views.${page}`, JSON.stringify(next));
    },
    [page, server, prefs.data, savePrefs],
  );

  const currentFilters = (): Record<string, string> => {
    const out: Record<string, string> = {};
    for (const k of filterKeys) {
      const v = params.get(k);
      if (v !== null && v !== "") out[k] = v;
    }
    return out;
  };

  /** Save the current filters and columns under `name` (replacing a view of the same name). */
  const saveView = (name: string) => {
    const trimmed = name.trim().slice(0, MAX_VIEW_NAME);
    if (trimmed === "") return;
    const view: SavedView = { name: trimmed, filters: currentFilters(), ...state };
    storeViews([...views.filter((v) => v.name !== trimmed), view]);
  };

  const applyView = (name: string) => {
    const view = views.find((v) => v.name === name);
    if (!view) return;
    update({ density: view.density, hidden: view.hidden, sizing: view.sizing });
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const k of filterKeys) next.delete(k);
        for (const [k, v] of Object.entries(view.filters)) next.set(k, v);
        return next;
      },
      { replace: true },
    );
  };

  const deleteView = (name: string) => {
    storeViews(views.filter((v) => v.name !== name));
  };

  const visibility = Object.fromEntries(state.hidden.map((id) => [id, false]));

  return {
    density: state.density,
    setDensity: (density: Density) => {
      update({ density });
    },
    hidden: state.hidden,
    setHidden: (hidden: string[]) => {
      update({ hidden });
    },
    sizing: state.sizing,
    setSizing: (sizing: ColumnSizing) => {
      update({ sizing });
    },
    visibility,
    views,
    /** False when the signed-in role may not save views (server mode, below Analyst). */
    canSave,
    saveView,
    applyView,
    deleteView,
  };
}

export type TableView = ReturnType<typeof useTableView>;
