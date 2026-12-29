/* eslint-disable jsx-a11y/no-noninteractive-element-to-interactive-role, jsx-a11y/no-noninteractive-element-interactions, react-hooks/incompatible-library -- an ARIA grid on a <table> with roving focus; TanStack Table is not memoisable by the React compiler */
/**
 * DataTable: TanStack Table v8 with a sticky header, sortable columns (aria-sort), right-aligned
 * numeric columns, row selection and keyboard navigation, and an optional virtualised mode
 * (TanStack Virtual) for 500+ rows.
 *
 * Keyboard: the table body is one tab stop. Up/Down (and Home/End, PageUp/PageDown) move the
 * active row, Enter activates it (onRowActivate), Esc calls onEscape (e.g. clear selection).
 *
 * I-26 refinements:
 *  - the first column is sticky when the table scrolls sideways;
 *  - columns resize by dragging the header edge, or from the keyboard: focus the separator and
 *    use Left/Right (16 px steps); double-click or Enter resets to the natural width;
 *  - columnVisibility hides columns (the Columns menu of TableViewControls);
 *  - multiSelect turns on keyboard multi-select: Space toggles the active row, Shift+Up/Down
 *    extends the selection, Ctrl/Cmd+A selects every row, Esc clears it; Ctrl/Cmd+click toggles
 *    and Shift+click selects a range. A selection bar shows the count and its actions.
 *
 *   <DataTable label="Clients" data={rows} columns={cols} getRowId={(r) => r.client_id}
 *              selectedId={client} onRowActivate={(r) => open(r.client_id)} />
 *
 * groupOf puts a heading over each run of rows with the same group, as long as the table keeps the
 * order of its data (a sorted table has no groups).
 *
 * handle.current.read() gives the table as data for a file (lib/csv.ts): the visible columns and
 * the rows in the order on screen, with the values behind the cells instead of their text.
 *
 * Column meta: { numeric: true } right-aligns and uses tabular mono figures; { mono: true } uses
 * the mono face (ids, hashes); { name: true } keeps a name that people choose to 32 characters and
 * gives it whole on hover, so that it never pushes the other columns away; { notOnPhone: true } leaves the column out below 640 px;
 * { onlyWide: true } leaves it out while the @container around the table is narrower than 64rem.
 *
 * Style: no zebra stripes; a stronger line under the header, 1 px row dividers below it; row hover
 * surface-sunken, selection accent-weak, 12 px sentence-case headers. The sort arrow shows on the
 * sorted column, and on the others only under the pointer or the focus. Inside a Panel body pass
 * className="-mx-4": rows then run edge to edge and the first and last cells' 16 px padding lines
 * text up with the panel title.
 */
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type Row,
  type RowData,
  type SortingState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowDown, ArrowUp, ArrowUpDown, Check } from "lucide-react";
import {
  Fragment,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type Ref,
} from "react";

import { cn } from "../../lib/cn";
import { rowHeight } from "../../lib/rowHeight";
import type { CsvCell } from "../../lib/csv";
import { formatCount } from "../../lib/format";
import { Button } from "./Button";

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars -- signature fixed by TanStack
  interface ColumnMeta<TData extends RowData, TValue> {
    numeric?: boolean;
    mono?: boolean;
    /** A name that people choose: cut where it would push the other columns away. */
    name?: boolean;
    /** Drawn in the header instead of its text, which stays the column's name in the menus. */
    headerContent?: ReactNode;
    /** Extra classes for this column's cells. */
    className?: string;
    /** Left out on a phone, where the columns that matter more would be pushed off the screen. */
    notOnPhone?: boolean;
    /** Left out in a narrow @container, where another column shows the same (EventTable.tsx). */
    onlyWide?: boolean;
    /** What a file holds for this column, when that is not its heading and its value. */
    csv?: readonly { header: string; value: (row: TData) => CsvCell }[];
  }
}

/** The table on screen as data. */
export interface TableContent {
  header: string[];
  rows: CsvCell[][];
}

export interface TableHandle {
  read: () => TableContent;
}

export type Density = "comfortable" | "compact";

/** Where a column is the last one on screen; others may be left out there. */
type LastWhere = "always" | "never" | "phone" | "narrow";

/** Column widths in px set by the user (absent: natural width). */
export type ColumnSizing = Record<string, number>;

export const MIN_COLUMN_PX = 48;
export const MAX_COLUMN_PX = 800;
export const RESIZE_STEP_PX = 16;

export interface MultiSelect {
  selected: ReadonlySet<string>;
  onChange: (selected: Set<string>) => void;
  /** Actions for the selection bar, given the selected ids in table order. */
  actions?: (ids: string[]) => ReactNode;
}

export interface DataTableProps<T> {
  label: string;
  data: readonly T[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- column value types vary per column
  columns: ColumnDef<T, any>[];
  getRowId: (row: T) => string;
  selectedId?: string | null;
  onRowActivate?: (row: T) => void;
  onEscape?: () => void;
  density?: Density;
  /** Virtualise rows; the table scrolls inside a box of this height (px). */
  virtualHeight?: number;
  /** Draws every row, and scrolls inside the table once it is taller than this (px). */
  maxHeight?: number;
  initialSorting?: SortingState;
  empty?: ReactNode;
  caption?: ReactNode;
  className?: string;
  /** Column id -> visible. Columns missing from the map are shown. */
  columnVisibility?: Record<string, boolean>;
  /** Controlled column widths; uncontrolled when omitted. */
  columnSizing?: ColumnSizing;
  onColumnSizingChange?: (sizing: ColumnSizing) => void;
  resizable?: boolean;
  stickyFirstColumn?: boolean;
  multiSelect?: MultiSelect;
  /** The heading a row stands under. */
  groupOf?: (row: T) => string;
  /** Rows of less weight (an earlier scoring): their text is muted, verdicts keep their colour. */
  isQuiet?: (row: T) => boolean;
  handle?: Ref<TableHandle>;
  /** Rows of several lines start at the top, so the first lines of all cells stand level. */
  tall?: boolean;
}

const ROW_PX: Record<Density, number> = { comfortable: 36, compact: 28 };

/** Cells stand 24 px apart; from this many columns on 16 px, so that the table fits its panel. */
const MANY_COLUMNS = 10;

export function DataTable<T>({
  label,
  data,
  columns,
  getRowId,
  selectedId = null,
  onRowActivate,
  onEscape,
  density = rowHeight(),
  virtualHeight,
  maxHeight,
  initialSorting = [],
  empty,
  caption,
  className,
  columnVisibility = {},
  columnSizing,
  onColumnSizingChange,
  resizable = true,
  stickyFirstColumn = true,
  multiSelect,
  groupOf,
  isQuiet,
  handle,
  tall = false,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting);
  const [active, setActive] = useState(0);
  const [anchor, setAnchor] = useState<number | null>(null);
  const [ownSizing, setOwnSizing] = useState<ColumnSizing>({});
  const sizing = columnSizing ?? ownSizing;
  const setSizing = (next: ColumnSizing) => {
    if (onColumnSizingChange) onColumnSizingChange(next);
    else setOwnSizing(next);
  };
  const table = useReactTable({
    data: data as T[],
    columns,
    state: { sorting, columnVisibility },
    onSortingChange: setSorting,
    getRowId: (row) => getRowId(row),
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });
  const rows = table.getRowModel().rows;
  useImperativeHandle(handle, () => ({
    read: () => {
      const shown = table.getVisibleLeafColumns().flatMap((column) => {
        const { header, meta } = column.columnDef;
        const own = meta?.csv?.map((c) => ({
          header: c.header,
          value: (row: Row<T>) => c.value(row.original),
        }));
        const name = typeof header === "string" ? header : column.id;
        return own ?? [{ header: name, value: (row: Row<T>) => row.getValue<CsvCell>(column.id) }];
      });
      return {
        header: shown.map((c) => c.header),
        rows: rows.map((row) => shown.map((c) => c.value(row))),
      };
    },
  }));
  const scrollRef = useRef<HTMLDivElement>(null);
  const bodyRef = useRef<HTMLTableSectionElement>(null);
  const rowPx = ROW_PX[density];
  const virtual = virtualHeight !== undefined;

  const virtualizer = useVirtualizer({
    count: virtual ? rows.length : 0,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowPx,
    overscan: 10,
  });

  // Keep the active row inside the data when the data shrinks.
  useEffect(() => {
    if (active > rows.length - 1) setActive(Math.max(0, rows.length - 1));
  }, [rows.length, active]);

  // The selected row becomes the active row.
  useEffect(() => {
    if (selectedId === null) return;
    const index = rows.findIndex((r) => r.id === selectedId);
    if (index >= 0) setActive(index);
  }, [selectedId, rows]);

  const focusRow = (index: number) => {
    const clamped = Math.max(0, Math.min(rows.length - 1, index));
    setActive(clamped);
    if (virtual) virtualizer.scrollToIndex(clamped);
    requestAnimationFrame(() => {
      bodyRef.current?.querySelector<HTMLElement>(`[data-index="${clamped}"]`)?.focus();
    });
  };

  const idsInRange = (from: number, to: number) =>
    rows.slice(Math.min(from, to), Math.max(from, to) + 1).map((r) => r.id);

  const toggle = (id: string) => {
    if (!multiSelect) return;
    const next = new Set(multiSelect.selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    multiSelect.onChange(next);
  };

  /** Shift+Up/Down: move and add the rows between the anchor and the new active row. */
  const extend = (to: number) => {
    if (!multiSelect) return;
    const clamped = Math.max(0, Math.min(rows.length - 1, to));
    const from = anchor ?? active;
    setAnchor(from);
    const next = new Set(multiSelect.selected);
    for (const id of idsInRange(from, clamped)) next.add(id);
    multiSelect.onChange(next);
    focusRow(clamped);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTableSectionElement>) => {
    const page = Math.max(1, Math.floor((virtualHeight ?? 360) / rowPx) - 1);
    if (multiSelect) {
      const row = rows[active];
      if (event.key === " " && row) {
        toggle(row.id);
        setAnchor(active);
        event.preventDefault();
        return;
      }
      if (event.shiftKey && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
        extend(active + (event.key === "ArrowDown" ? 1 : -1));
        event.preventDefault();
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "a") {
        multiSelect.onChange(new Set(rows.map((r) => r.id)));
        event.preventDefault();
        return;
      }
      if (event.key === "Escape" && multiSelect.selected.size > 0) {
        multiSelect.onChange(new Set());
        setAnchor(null);
        event.preventDefault();
        event.stopPropagation();
        return;
      }
    }
    switch (event.key) {
      case "ArrowDown":
        setAnchor(null);
        focusRow(active + 1);
        break;
      case "ArrowUp":
        setAnchor(null);
        focusRow(active - 1);
        break;
      case "Home":
        focusRow(0);
        break;
      case "End":
        focusRow(rows.length - 1);
        break;
      case "PageDown":
        focusRow(active + page);
        break;
      case "PageUp":
        focusRow(active - page);
        break;
      case "Enter": {
        const row = rows[active];
        if (row && onRowActivate) onRowActivate(row.original);
        break;
      }
      case "Escape":
        onEscape?.();
        break;
      default:
        return;
    }
    event.preventDefault();
  };

  const sizedStyle = (columnId: string): React.CSSProperties | undefined => {
    const px = sizing[columnId];
    return px === undefined ? undefined : { width: px, minWidth: px, maxWidth: px };
  };
  const firstColumnId = table.getVisibleLeafColumns()[0]?.id;
  /** Where a column is the last one on screen: always, on a phone, or in a narrow container. */
  const lastWhere = (columnId: string): LastWhere => {
    const all = table.getVisibleLeafColumns();
    const after = all.slice(all.findIndex((c) => c.id === columnId) + 1);
    const metas = after.map((c) => c.columnDef.meta);
    if (after.length === 0) return "always";
    if (metas.every((m) => m?.onlyWide)) return "narrow";
    return metas.every((m) => m?.notOnPhone === true || m?.onlyWide === true) ? "phone" : "never";
  };
  const sticky = (columnId: string) => stickyFirstColumn && columnId === firstColumnId;
  // A control that gets the focus is scrolled out from under the fixed column, not only into the box.
  useEffect(() => {
    const box = scrollRef.current;
    const fixed = box?.querySelector<HTMLElement>("th");
    if (!stickyFirstColumn || !box || !fixed || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      box.style.scrollPaddingLeft = `${String(fixed.offsetWidth)}px`;
    });
    observer.observe(fixed);
    // The browser leaves a control alone when a little of it can be seen beside the fixed column.
    const uncover = ({ target }: FocusEvent) => {
      if (!(target instanceof HTMLElement)) return;
      const cell = target.closest<HTMLTableCellElement>("td, th");
      if (!cell || cell.cellIndex === 0) return;
      const under = fixed.getBoundingClientRect().right - target.getBoundingClientRect().left;
      if (under > 0) box.scrollLeft -= under + 4;
    };
    box.addEventListener("focusin", uncover);
    return () => {
      observer.disconnect();
      box.removeEventListener("focusin", uncover);
    };
  }, [stickyFirstColumn, firstColumnId]);

  const renderRow = (row: Row<T>, index: number, style?: React.CSSProperties) => {
    const selected = row.id === selectedId;
    const checked = multiSelect?.selected.has(row.id) ?? false;
    return (
      <tr
        key={row.id}
        data-index={index}
        tabIndex={index === active ? 0 : -1}
        aria-selected={multiSelect ? checked : selected}
        {...(multiSelect && selected ? { "aria-current": true } : {})}
        onClick={(e) => {
          if (multiSelect && (e.ctrlKey || e.metaKey)) {
            toggle(row.id);
            setActive(index);
            setAnchor(index);
            return;
          }
          if (multiSelect && e.shiftKey) {
            const next = new Set(multiSelect.selected);
            for (const id of idsInRange(anchor ?? active, index)) next.add(id);
            multiSelect.onChange(next);
            setActive(index);
            return;
          }
          setActive(index);
          onRowActivate?.(row.original);
        }}
        onFocus={() => {
          setActive(index);
        }}
        style={{ height: rowPx, ...style }}
        className={cn(
          "group border-b border-border last:border-b-0",
          // one ground only: two background classes on one element compete in the stylesheet
          selected || checked ? "bg-accent-weak" : "bg-surface hover:bg-surface-sunken",
          // a row that joins a live table fades in; one that scrolls into view does not
          !virtual && "animate-fade",
          onRowActivate && "cursor-pointer",
          isQuiet?.(row.original) === true && "text-ink-muted",
          selected && "shadow-[inset_2px_0_0_var(--ds-accent)]",
          "focus-visible:outline-offset-[-2px]",
        )}
      >
        {row.getVisibleCells().map((cell) => {
          const meta = cell.column.columnDef.meta;
          const first = sticky(cell.column.id);
          const sized = sizedStyle(cell.column.id);
          const content = flexRender(cell.column.columnDef.cell, cell.getContext());
          return (
            <td
              key={cell.id}
              style={sized}
              title={meta?.name === true ? String(cell.getValue()) : undefined}
              className={cn(
                pad,
                "whitespace-nowrap first:pl-4 last:pr-4",
                tall && "py-2 align-top",
                density === "compact" ? "text-sm" : "text-base",
                meta?.numeric && "text-right font-mono text-sm tabular",
                meta?.mono && "font-mono text-sm",
                meta?.name && "max-w-[32ch] truncate max-sm:max-w-[18ch]",
                meta?.notOnPhone && "max-sm:hidden",
                meta?.onlyWide && "@max-5xl:hidden",
                sized && "overflow-hidden text-ellipsis",
                first &&
                  cn(
                    "sticky left-0 z-[1]",
                    selected || checked
                      ? "bg-accent-weak"
                      : "bg-surface group-hover:bg-surface-sunken",
                    selected && "shadow-[inset_2px_0_0_var(--ds-accent)]",
                  ),
                meta?.className,
              )}
            >
              {first && multiSelect ? (
                <span className="flex items-center gap-2.5">
                  <span
                    aria-hidden
                    className={cn(
                      "inline-flex size-4 shrink-0 items-center justify-center rounded-[3px] border",
                      checked ? "border-accent bg-accent text-surface" : "border-ink-subtle",
                    )}
                  >
                    {checked && <Check className="size-3" />}
                  </span>
                  {meta?.name ? <span className="min-w-0 truncate">{content}</span> : content}
                </span>
              ) : (
                content
              )}
            </td>
          );
        })}
      </tr>
    );
  };

  const virtualItems = virtual ? virtualizer.getVirtualItems() : [];
  const padTop = virtualItems[0]?.start ?? 0;
  const padBottom = virtual ? virtualizer.getTotalSize() - (virtualItems.at(-1)?.end ?? 0) : 0;
  const colCount = table.getVisibleLeafColumns().length;
  const pad = colCount >= MANY_COLUMNS ? "px-2" : "px-3";

  /** The group heading above this row, or null when it continues the group before it. */
  const headingOf = (index: number): string | null => {
    const row = rows[index];
    if (groupOf === undefined || sorting.length > 0 || row === undefined) return null;
    const before = rows[index - 1];
    const heading = groupOf(row.original);
    return before !== undefined && groupOf(before.original) === heading ? null : heading;
  };
  const headings = virtual ? 0 : rows.filter((_, i) => headingOf(i) !== null).length;

  const selectedIds = multiSelect
    ? rows.filter((r) => multiSelect.selected.has(r.id)).map((r) => r.id)
    : [];

  const grid = (
    <div
      ref={scrollRef}
      // Positioned, so the words for screen readers inside it scroll with it and never widen the page.
      className={cn("relative scroll-pt-10 overflow-auto", !multiSelect && className)}
      style={virtual ? { height: virtualHeight } : { maxHeight }}
    >
      <table
        role="grid"
        aria-label={label}
        aria-rowcount={rows.length + headings + 1}
        {...(multiSelect ? { "aria-multiselectable": true } : {})}
        className="w-full border-collapse"
      >
        {caption !== undefined && <caption className="sr-only">{caption}</caption>}
        <thead className="sticky top-0 z-10 bg-surface">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id} className="border-b border-border-strong">
              {group.headers.map((header) => {
                const meta = header.column.columnDef.meta;
                const sorted = header.column.getIsSorted();
                const canSort = header.column.getCanSort();
                const content = header.isPlaceholder
                  ? null
                  : (meta?.headerContent ??
                    flexRender(header.column.columnDef.header, header.getContext()));
                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={
                      sorted === "asc"
                        ? "ascending"
                        : sorted === "desc"
                          ? "descending"
                          : canSort
                            ? "none"
                            : undefined
                    }
                    style={sizedStyle(header.column.id)}
                    className={cn(
                      pad,
                      "relative h-9 text-xs font-medium whitespace-nowrap text-ink-muted first:pl-4 last:pr-4",
                      meta?.numeric ? "text-right" : "text-left",
                      meta?.notOnPhone && "max-sm:hidden",
                      meta?.onlyWide && "@max-5xl:hidden",
                      sticky(header.column.id) && "sticky left-0 z-[2] bg-surface",
                    )}
                  >
                    {canSort ? (
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className={cn(
                          "group/sort flex h-8 w-full items-center gap-1 rounded-sm hover:text-ink",
                          meta?.numeric && "flex-row-reverse",
                          sorted !== false && "text-ink",
                        )}
                      >
                        {content}
                        {sorted === "asc" ? (
                          <ArrowUp aria-hidden className="size-4 shrink-0" />
                        ) : sorted === "desc" ? (
                          <ArrowDown aria-hidden className="size-4 shrink-0" />
                        ) : (
                          <ArrowUpDown
                            aria-hidden
                            className="size-4 shrink-0 text-ink-subtle opacity-0 group-hover/sort:opacity-100 group-focus-visible/sort:opacity-100"
                          />
                        )}
                      </button>
                    ) : (
                      content
                    )}
                    {resizable && (
                      <ColumnResizer
                        last={lastWhere(header.column.id)}
                        label={
                          typeof header.column.columnDef.header === "string"
                            ? header.column.columnDef.header
                            : header.column.id
                        }
                        width={sizing[header.column.id]}
                        onResize={(px) => {
                          const id = header.column.id;
                          const rest = Object.fromEntries(
                            Object.entries(sizing).filter(([k]) => k !== id),
                          );
                          setSizing(px === null ? rest : { ...rest, [id]: px });
                        }}
                      />
                    )}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody ref={bodyRef} onKeyDown={onKeyDown}>
          {rows.length === 0 && (
            <tr>
              <td colSpan={colCount} className="px-4 text-left">
                {empty ?? "No rows."}
              </td>
            </tr>
          )}
          {virtual ? (
            <>
              {padTop > 0 && (
                <tr aria-hidden>
                  <td colSpan={colCount} style={{ height: padTop, padding: 0 }} />
                </tr>
              )}
              {virtualItems.map((item) => {
                const row = rows[item.index];
                return row ? renderRow(row, item.index) : null;
              })}
              {padBottom > 0 && (
                <tr aria-hidden>
                  <td colSpan={colCount} style={{ height: padBottom, padding: 0 }} />
                </tr>
              )}
            </>
          ) : (
            rows.map((row, index) => {
              const heading = headingOf(index);
              if (heading === null) return renderRow(row, index);
              return (
                <Fragment key={row.id}>
                  <tr className="border-b border-border">
                    <th
                      scope="rowgroup"
                      colSpan={colCount}
                      className={cn(
                        "h-9 px-4 pb-1.5 text-left align-bottom text-xs font-medium text-ink",
                        index > 0 && "border-t border-border-strong",
                      )}
                    >
                      {heading}
                    </th>
                  </tr>
                  {renderRow(row, index)}
                </Fragment>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
  if (!multiSelect) return grid;
  return (
    <div className={className}>
      {selectedIds.length > 0 && (
        <div
          role="region"
          aria-label="Selection"
          className="flex items-center gap-3 border-b border-border bg-accent-weak px-4 py-2 text-sm"
        >
          <span className="font-medium text-ink" aria-live="polite">
            {formatCount(selectedIds.length)} selected
          </span>
          {multiSelect.actions?.(selectedIds)}
          <Button
            size="sm"
            variant="ghost"
            className="ml-auto"
            onClick={() => {
              multiSelect.onChange(new Set());
            }}
          >
            Clear selection
          </Button>
        </div>
      )}
      {grid}
    </div>
  );
}

/**
 * The drag handle on a header's right edge; also a focusable separator (Left/Right resize,
 * Enter or double-click resets). It is 24 px wide to the pointer (WCAG 2.5.8) and shows as a line
 * of 2 px; the last one stands inside the table, which it must not make wider.
 */
const LAST: Record<LastWhere, string> = {
  always: "right-0 after:right-0",
  never: "-right-3 after:right-[11px]",
  phone: "-right-3 after:right-[11px] max-sm:right-0 max-sm:after:right-0",
  narrow: "-right-3 after:right-[11px] @max-5xl:right-0 @max-5xl:after:right-0",
};

function ColumnResizer({
  label,
  width,
  last,
  onResize,
}: {
  label: string;
  width: number | undefined;
  last: LastWhere;
  onResize: (px: number | null) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const current = () =>
    width ?? Math.round(ref.current?.parentElement?.getBoundingClientRect().width ?? 120);
  const clamp = (px: number) => Math.max(MIN_COLUMN_PX, Math.min(MAX_COLUMN_PX, Math.round(px)));
  const onPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    const startX = e.clientX;
    const startWidth = current();
    const move = (ev: PointerEvent) => {
      onResize(clamp(startWidth + ev.clientX - startX));
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  return (
    <div
      ref={ref}
      role="separator"
      aria-orientation="vertical"
      aria-label={`Resize ${label} column`}
      aria-valuemin={MIN_COLUMN_PX}
      aria-valuemax={MAX_COLUMN_PX}
      aria-valuenow={width ?? MIN_COLUMN_PX}
      aria-valuetext={width === undefined ? "natural width" : `${String(width)} pixels`}
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a focusable separator is a widget (WAI-ARIA window splitter)
      tabIndex={0}
      onPointerDown={onPointerDown}
      onClick={(e) => {
        e.stopPropagation();
      }}
      onDoubleClick={() => {
        onResize(null);
      }}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          onResize(clamp(current() + (e.key === "ArrowRight" ? RESIZE_STEP_PX : -RESIZE_STEP_PX)));
        } else if (e.key === "Enter") {
          onResize(null);
        } else return;
        e.preventDefault();
        e.stopPropagation();
      }}
      className={cn(
        "absolute top-1.5 bottom-1.5 z-[1] w-6 cursor-col-resize touch-none",
        "after:absolute after:inset-y-0 after:w-0.5 after:rounded-sm hover:after:bg-border-strong focus-visible:after:bg-accent",
        LAST[last],
      )}
    />
  );
}
