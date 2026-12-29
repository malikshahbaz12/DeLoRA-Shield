/**
 * Under a list that shows only its newest entries: how many there are, and more of them. Nothing
 * when the list was never longer than what a page begins with.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { LIST_MOST, LIST_STEP, type ListLength } from "../../api/queries";
import { Button } from "../../design/primitives/Button";
import { formatCount } from "../../lib/format";

export interface MoreRowsProps {
  query: UseQueryResult<{ items: readonly unknown[]; total: number }>;
  rows: ListLength;
  onRows: (rows: ListLength) => void;
}

export function MoreRows({ query, rows, onRows }: MoreRowsProps) {
  const said = useRef<HTMLParagraphElement>(null);
  const pressed = useRef(false);
  const shown = query.data?.items.length ?? 0;
  const total = query.data?.total ?? 0;
  const left = total - shown;
  useEffect(() => {
    // The pressed button went away with the last rows: the reader goes on from the line beside it.
    if (left > 0 || !pressed.current) return;
    pressed.current = false;
    said.current?.focus();
  }, [left]);
  if (total <= LIST_STEP) return null;
  const longer = rows === "all" ? LIST_MOST : rows + LIST_STEP;
  const ask = (next: ListLength) => () => {
    pressed.current = true;
    onRows(next);
  };
  const busy = query.isPlaceholderData;
  return (
    <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-2">
      <p ref={said} tabIndex={-1} role="status" className="text-sm text-ink-muted tabular-nums">
        {left > 0
          ? `The newest ${formatCount(shown)} of ${formatCount(total)}`
          : `All ${formatCount(total)}`}
      </p>
      {left > 0 && (
        <div className="flex flex-wrap gap-2">
          {left > LIST_STEP && longer <= LIST_MOST && (
            <Button
              size="sm"
              loading={busy && rows !== "all"}
              disabled={busy}
              onClick={ask(longer)}
            >
              {`Show ${formatCount(LIST_STEP)} more`}
            </Button>
          )}
          <Button size="sm" loading={busy && rows === "all"} disabled={busy} onClick={ask("all")}>
            {`Show all ${formatCount(total)}`}
          </Button>
        </div>
      )}
    </div>
  );
}
