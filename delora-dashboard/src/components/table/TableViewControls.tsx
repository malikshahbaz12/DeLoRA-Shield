/**
 * Table view controls (I-26): density toggle, a Columns menu (show or hide columns; the first
 * column always shows) and a Views menu (save the current filters and columns under a name,
 * apply or delete a saved view). Everything is reachable from the keyboard; menus are Radix
 * popovers that trap nothing and close on Esc.
 */
import { Bookmark, Columns3, Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "../../design/primitives/Button";
import { IconButton } from "../../design/primitives/IconButton";
import { Popover } from "../../design/primitives/Popover";
import { toast } from "../../lib/toast";
import { MAX_VIEW_NAME, type TableView } from "./useTableView";

export interface ColumnChoice {
  id: string;
  label: string;
}

/** The hideable columns of a TanStack column list: every column but the first (sticky) one. */
export function columnChoices(
  columns: readonly { id?: string; header?: unknown; accessorKey?: unknown }[],
): ColumnChoice[] {
  return columns.slice(1).map((c) => {
    const id = c.id ?? (typeof c.accessorKey === "string" ? c.accessorKey : "");
    return { id, label: typeof c.header === "string" ? c.header : id };
  });
}

export function TableViewControls({
  view,
  columns,
}: {
  view: TableView;
  /** Columns the user may hide (leave the first column out). */
  columns: readonly ColumnChoice[];
}) {
  const [name, setName] = useState("");
  const nameId = useId();
  return (
    <div className="flex items-center gap-2">
      <Popover
        label="Saved views"
        align="end"
        trigger={
          <Button size="sm" variant="ghost">
            <Bookmark aria-hidden className="size-4" />
            Views
          </Button>
        }
      >
        <div className="w-64 space-y-3">
          {view.views.length === 0 ? (
            <p className="text-sm text-ink-muted">No saved views on this page yet.</p>
          ) : (
            <ul aria-label="Saved views" className="space-y-1">
              {view.views.map((v) => (
                <li key={v.name} className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-label={`Apply view ${v.name}`}
                    className="h-8 min-w-0 flex-1 truncate rounded-sm px-2 text-left text-sm text-ink hover:bg-surface-sunken"
                    onClick={() => {
                      view.applyView(v.name);
                      toast(`View “${v.name}” applied.`);
                    }}
                  >
                    {v.name}
                  </button>
                  {view.canSave && (
                    <IconButton
                      size="sm"
                      icon={Trash2}
                      label={`Delete view ${v.name}`}
                      onClick={() => {
                        view.deleteView(v.name);
                      }}
                    />
                  )}
                </li>
              ))}
            </ul>
          )}
          {view.canSave && (
            <form
              className="flex items-end gap-2 border-t border-border pt-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (name.trim() === "") return;
                view.saveView(name);
                toast(`View “${name.trim()}” saved.`, { tone: "success" });
                setName("");
              }}
            >
              <label htmlFor={nameId} className="flex min-w-0 flex-1 flex-col gap-1 text-sm">
                <span className="text-ink-muted">Save current view as</span>
                <input
                  id={nameId}
                  value={name}
                  maxLength={MAX_VIEW_NAME}
                  onChange={(e) => {
                    setName(e.target.value);
                  }}
                  placeholder="Quarantined only"
                  className="h-8 rounded-sm border border-border bg-surface px-2 text-sm"
                />
              </label>
              <Button size="sm" type="submit" disabled={name.trim() === ""}>
                Save
              </Button>
            </form>
          )}
        </div>
      </Popover>
      <Popover
        label="Columns"
        align="end"
        trigger={
          <Button size="sm" variant="ghost">
            <Columns3 aria-hidden className="size-4" />
            Columns
          </Button>
        }
      >
        <fieldset className="w-56 space-y-1">
          <legend className="mb-1 text-sm text-ink-muted">Show columns</legend>
          {columns.map((c) => {
            const shown = !view.hidden.includes(c.id);
            return (
              <label key={c.id} className="flex h-8 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={shown}
                  onChange={() => {
                    view.setHidden(
                      shown ? [...view.hidden, c.id] : view.hidden.filter((h) => h !== c.id),
                    );
                  }}
                  className="size-4 accent-accent"
                />
                {c.label}
              </label>
            );
          })}
          {Object.keys(view.sizing).length > 0 && (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                view.setSizing({});
              }}
            >
              Reset column widths
            </Button>
          )}
        </fieldset>
      </Popover>
      <Button
        size="sm"
        variant="ghost"
        aria-pressed={view.density === "compact"}
        onClick={() => {
          view.setDensity(view.density === "compact" ? "comfortable" : "compact");
        }}
      >
        Compact rows
      </Button>
    </div>
  );
}
