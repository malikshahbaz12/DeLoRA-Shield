/* eslint-disable jsx-a11y/no-noninteractive-element-to-interactive-role, jsx-a11y/no-noninteractive-element-interactions, react-hooks/incompatible-library -- an ARIA grid on a <table> with roving focus; TanStack Table is not memoisable by the React compiler */
/**
 * DataTable: TanStack Table v8 with a sticky header, sortable columns (aria-sort), right-aligned
 * numeric columns, row selection and keyboard navigation, and an optional virtualised mode
 * (TanStack Virtual) for 500+ rows.
 *
 * Keyboard: the table body is one tab stop. Up/Down (and Home/End, PageUp/PageDown) move the
 * active row, Enter activates it (onRowActivate), Esc calls onEscape (e.g. clear selection).
 *
 *   <DataTable label="Clients" data={rows} columns={cols} getRowId={(r) => r.client_id}
 *              selectedId={client} onRowActivate={(r) => open(r.client_id)} />
 *
 * Column meta: { numeric: true } right-aligns and uses tabular mono figures; { mono: true } uses
 * the mono face (ids, hashes).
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
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { cn } from "../../lib/cn";

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars -- signature fixed by TanStack
  interface ColumnMeta<TData extends RowData, TValue> {
    numeric?: boolean;
    mono?: boolean;
    /** Extra classes for this column's cells. */
    className?: string;
  }
}

export type Density = "comfortable" | "compact";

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
  initialSorting?: SortingState;
  empty?: ReactNode;
  caption?: ReactNode;
  className?: string;
}

const ROW_PX: Record<Density, number> = { comfortable: 36, compact: 28 };

export function DataTable<T>({
  label,
  data,
  columns,
  getRowId,
  selectedId = null,
  onRowActivate,
  onEscape,
  density = "comfortable",
  virtualHeight,
  initialSorting = [],
  empty,
  caption,
  className,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting);
  const [active, setActive] = useState(0);
  const table = useReactTable({
    data: data as T[],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getRowId: (row) => getRowId(row),
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });
  const rows = table.getRowModel().rows;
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

  const onKeyDown = (event: KeyboardEvent<HTMLTableSectionElement>) => {
    const page = Math.max(1, Math.floor((virtualHeight ?? 360) / rowPx) - 1);
    switch (event.key) {
      case "ArrowDown":
        focusRow(active + 1);
        break;
      case "ArrowUp":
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

  const renderRow = (row: Row<T>, index: number, style?: React.CSSProperties) => {
    const selected = row.id === selectedId;
    return (
      <tr
        key={row.id}
        data-index={index}
        tabIndex={index === active ? 0 : -1}
        aria-selected={selected}
        onClick={() => {
          setActive(index);
          onRowActivate?.(row.original);
        }}
        onFocus={() => {
          setActive(index);
        }}
        style={{ height: rowPx, ...style }}
        className={cn(
          "border-b border-border last:border-b-0",
          onRowActivate && "cursor-pointer hover:bg-surface-muted",
          selected && "bg-surface-muted shadow-[inset_2px_0_0_var(--ds-accent)]",
          "focus-visible:outline-offset-[-2px]",
        )}
      >
        {row.getVisibleCells().map((cell) => {
          const meta = cell.column.columnDef.meta;
          return (
            <td
              key={cell.id}
              className={cn(
                "px-3 whitespace-nowrap",
                density === "compact" ? "text-sm" : "text-base",
                meta?.numeric && "text-right font-mono text-sm tabular",
                meta?.mono && "font-mono text-sm",
                meta?.className,
              )}
            >
              {flexRender(cell.column.columnDef.cell, cell.getContext())}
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

  return (
    <div
      ref={scrollRef}
      className={cn("overflow-auto", className)}
      style={virtual ? { height: virtualHeight } : undefined}
    >
      <table
        role="grid"
        aria-label={label}
        aria-rowcount={rows.length + 1}
        className="w-full border-collapse"
      >
        {caption !== undefined && <caption className="sr-only">{caption}</caption>}
        <thead className="sticky top-0 z-10 bg-surface">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id} className="border-b border-border">
              {group.headers.map((header) => {
                const meta = header.column.columnDef.meta;
                const sorted = header.column.getIsSorted();
                const canSort = header.column.getCanSort();
                const content = header.isPlaceholder
                  ? null
                  : flexRender(header.column.columnDef.header, header.getContext());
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
                    className={cn(
                      "h-9 px-3 text-sm font-medium whitespace-nowrap text-muted",
                      meta?.numeric ? "text-right" : "text-left",
                    )}
                  >
                    {canSort ? (
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className={cn(
                          "inline-flex items-center gap-1 hover:text-text",
                          meta?.numeric && "flex-row-reverse",
                        )}
                      >
                        {content}
                        {sorted === "asc" ? (
                          <ArrowUp aria-hidden className="size-3" />
                        ) : sorted === "desc" ? (
                          <ArrowDown aria-hidden className="size-3" />
                        ) : (
                          <ArrowUpDown aria-hidden className="size-3 opacity-40" />
                        )}
                      </button>
                    ) : (
                      content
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
              <td colSpan={colCount} className="px-3 py-6 text-center text-muted">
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
            rows.map((row, index) => renderRow(row, index))
          )}
        </tbody>
      </table>
    </div>
  );
}
