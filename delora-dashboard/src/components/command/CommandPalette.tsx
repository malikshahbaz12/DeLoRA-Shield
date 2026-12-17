/**
 * Command palette (I-26), opened with Ctrl/Cmd+K. An ARIA combobox (the search box) controls a
 * listbox of commands grouped by kind; the list filters with fuzzy matching as you type.
 *
 * With an empty query each group previews its first GROUP_PREVIEW commands; typing searches all.
 * Keyboard only: type to filter, Up/Down (or Ctrl+N/Ctrl+P) move the active option, Home/End jump
 * with Ctrl, Enter runs it, Esc closes and returns focus. Focus never leaves the search box; the
 * active option is announced through aria-activedescendant.
 */
import { Search } from "lucide-react";
import { Dialog as R } from "radix-ui";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { fuzzyFilter } from "../../lib/fuzzy";

export interface Command {
  id: string;
  group: string;
  label: string;
  /** Extra words the search also matches (not shown). */
  keywords?: string;
  /** Short right-hand hint, e.g. a shortcut or the current value. */
  hint?: string;
  run: () => void;
}

export const MAX_RESULTS = 60;
/** With an empty query each group shows at most this many commands (type to see the rest). */
export const GROUP_PREVIEW = 8;

export function CommandPalette({
  open,
  onOpenChange,
  commands,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  commands: readonly Command[];
}) {
  return (
    <R.Root open={open} onOpenChange={onOpenChange}>
      <R.Portal>
        <R.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <R.Content
          aria-describedby={undefined}
          className="fixed top-[12vh] left-1/2 z-50 flex max-h-[70vh] w-[min(640px,calc(100vw-32px))] -translate-x-1/2 flex-col rounded-lg border border-border bg-surface shadow-overlay"
        >
          <R.Title className="sr-only">Command palette</R.Title>
          {/* The body unmounts on close, so the query and active option reset each time. */}
          <PaletteBody
            commands={commands}
            close={() => {
              onOpenChange(false);
            }}
          />
        </R.Content>
      </R.Portal>
    </R.Root>
  );
}

function PaletteBody({ commands, close }: { commands: readonly Command[]; close: () => void }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const listId = useId();
  const listRef = useRef<HTMLDivElement>(null);

  const results = useMemo(() => {
    if (query.trim() === "") {
      const seen = new Map<string, number>();
      return commands.filter((c) => {
        const n = (seen.get(c.group) ?? 0) + 1;
        seen.set(c.group, n);
        return n <= GROUP_PREVIEW;
      });
    }
    return fuzzyFilter(
      query,
      commands,
      (c) => c.label,
      (c) => `${c.group} ${c.keywords ?? ""}`,
    ).slice(0, MAX_RESULTS);
  }, [query, commands]);
  // Group in first-appearance order, keeping the ranking inside each group.
  const groups = useMemo(() => {
    const map = new Map<string, Command[]>();
    for (const c of results) map.set(c.group, [...(map.get(c.group) ?? []), c]);
    return [...map.entries()];
  }, [results]);
  const ordered = useMemo(() => groups.flatMap(([, items]) => items), [groups]);
  const current = Math.min(active, Math.max(0, ordered.length - 1));

  const optionId = (index: number) => `${listId}-opt-${String(index)}`;
  useEffect(() => {
    listRef.current
      ?.querySelector(`#${CSS.escape(optionId(current))}`)
      ?.scrollIntoView({ block: "nearest" });
  });

  const run = (command: Command | undefined) => {
    if (!command) return;
    close();
    command.run();
  };

  const move = (delta: number) => {
    if (ordered.length === 0) return;
    setActive((current + delta + ordered.length) % ordered.length);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || (e.ctrlKey && e.key === "n")) move(1);
    else if (e.key === "ArrowUp" || (e.ctrlKey && e.key === "p")) move(-1);
    else if (e.ctrlKey && e.key === "Home") setActive(0);
    else if (e.ctrlKey && e.key === "End") setActive(Math.max(0, ordered.length - 1));
    else if (e.key === "Enter") run(ordered[current]);
    else return;
    e.preventDefault();
  };

  let index = -1;
  return (
    <>
      <div className="flex items-center gap-2 border-b border-border px-4">
        <Search aria-hidden className="size-4 shrink-0 text-ink-muted" />
        <input
          role="combobox"
          aria-label="Search commands"
          aria-expanded="true"
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={ordered.length > 0 ? optionId(current) : undefined}
          autoComplete="off"
          spellCheck={false}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
          placeholder="Go to a page, switch run, open a client…"
          className="h-12 min-w-0 flex-1 bg-transparent text-md text-ink outline-none placeholder:text-ink-subtle"
        />
        <kbd className="rounded-sm border border-border px-1.5 font-mono text-xs text-ink-muted">
          Esc
        </kbd>
      </div>
      <div
        ref={listRef}
        id={listId}
        role="listbox"
        aria-label="Commands"
        className="min-h-0 flex-1 overflow-y-auto p-2"
      >
        {groups.map(([group, items]) => (
          <div key={group} role="group" aria-label={group} className="mb-2 last:mb-0">
            <div aria-hidden className="px-2 py-1 text-xs font-medium text-ink-muted">
              {group}
            </div>
            {items.map((c) => {
              index += 1;
              const i = index;
              const isActive = i === current;
              return (
                // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/interactive-supports-focus -- combobox options stay unfocused; the search box drives them via aria-activedescendant
                <div
                  key={c.id}
                  id={optionId(i)}
                  role="option"
                  aria-selected={isActive}
                  data-command={c.id}
                  onMouseMove={() => {
                    if (!isActive) setActive(i);
                  }}
                  onMouseDown={(e) => {
                    e.preventDefault();
                  }}
                  onClick={() => {
                    run(c);
                  }}
                  className={cn(
                    "flex h-9 cursor-pointer items-center justify-between gap-3 rounded-sm px-2 text-base text-ink",
                    isActive && "bg-accent-weak",
                  )}
                >
                  <span className="truncate">{c.label}</span>
                  {c.hint !== undefined && (
                    <span className="shrink-0 font-mono text-xs text-ink-muted">{c.hint}</span>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
      <p
        role="status"
        className={
          ordered.length === 0 ? "px-4 pb-6 text-center text-base text-ink-muted" : "sr-only"
        }
      >
        {ordered.length === 0
          ? `No commands match “${query}”.`
          : `${formatCount(ordered.length)} commands`}
      </p>
    </>
  );
}
