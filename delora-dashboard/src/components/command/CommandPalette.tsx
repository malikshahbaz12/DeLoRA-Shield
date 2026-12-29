/**
 * Command palette (I-26), opened with Ctrl/Cmd+K. An ARIA combobox (the search box) controls a
 * listbox of commands grouped by kind; the list filters with fuzzy matching as you type, and the
 * letters that matched are underlined.
 *
 * With an empty query each group previews its first GROUP_PREVIEW commands, what was open last
 * before all others; typing searches all.
 * Keyboard only: type to filter, Up/Down (or Ctrl+N/Ctrl+P) move the active option, Home/End jump
 * with Ctrl, Enter runs it, Esc closes and returns focus. Focus never leaves the search box; the
 * active option is announced through aria-activedescendant.
 */
import { Search, type LucideIcon } from "lucide-react";
import { Dialog as R } from "radix-ui";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { useReturnFocus } from "../../design/primitives/useReturnFocus";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { fuzzyFilter, matchRanges } from "../../lib/fuzzy";
import { KeyCaps, KeyHints } from "../shared/KeyHints";

export interface Command {
  id: string;
  group: string;
  label: string;
  /** Extra words the search also matches (not shown). */
  keywords?: string;
  /** The mark before the label: a page's icon, a client's verdict, the run that is on screen. */
  icon?: LucideIcon;
  iconClass?: string;
  /** What is known of it, at the right. */
  detail?: ReactNode;
  /** The keys that do the same. */
  keys?: readonly string[];
  /** For a command of the Recent group: the command elsewhere in the list that does the same. */
  same?: string;
  run: () => void;
}

export const RECENT_GROUP = "Recent";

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
  const returnFocus = useReturnFocus(open);
  return (
    <R.Root open={open} onOpenChange={onOpenChange}>
      <R.Portal>
        <R.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <R.Content
          aria-describedby={undefined}
          onCloseAutoFocus={returnFocus}
          className="fixed top-[12vh] left-1/2 z-50 flex max-h-[70vh] w-[min(720px,calc(100vw-32px))] -translate-x-1/2 flex-col rounded-lg border border-border bg-surface shadow-overlay"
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
  // By its id: a run or a round that arrives meanwhile may be listed above it.
  const [active, setActive] = useState<string | null>(null);
  const listId = useId();
  const listRef = useRef<HTMLDivElement>(null);

  const results = useMemo(() => {
    if (query.trim() === "") {
      const seen = new Map<string, number>();
      const recent = new Set(commands.map((c) => c.same));
      return commands.filter((c) => {
        if (recent.has(c.id)) return false;
        const n = (seen.get(c.group) ?? 0) + 1;
        seen.set(c.group, n);
        return n <= GROUP_PREVIEW;
      });
    }
    return fuzzyFilter(
      query,
      commands.filter((c) => c.group !== RECENT_GROUP),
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
  const current = Math.max(
    0,
    ordered.findIndex((c) => c.id === active),
  );
  const choose = (index: number) => {
    setActive(ordered[index]?.id ?? null);
  };

  const optionId = (index: number) => `${listId}-opt-${String(index)}`;
  useEffect(() => {
    listRef.current
      ?.querySelector(`#${CSS.escape(optionId(current))}`)
      ?.scrollIntoView({ block: "nearest" });
  });

  // The label keeps its text in one piece: the marks are drawn on it, not put into it.
  useEffect(() => {
    if (!("highlights" in CSS)) return;
    const ranges = [...(listRef.current?.querySelectorAll("[data-label]") ?? [])].flatMap((l) => {
      const text = l.firstChild;
      if (!(text instanceof Text)) return [];
      return matchRanges(query, text.data).map(([from, to]) => {
        const range = new Range();
        range.setStart(text, from);
        range.setEnd(text, to);
        return range;
      });
    });
    CSS.highlights.set("match", new Highlight(...ranges));
    return () => {
      CSS.highlights.delete("match");
    };
  }, [query, ordered]);

  const run = (command: Command | undefined) => {
    if (!command) return;
    close();
    command.run();
  };

  const move = (delta: number) => {
    if (ordered.length === 0) return;
    choose((current + delta + ordered.length) % ordered.length);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || (e.ctrlKey && e.key === "n")) move(1);
    else if (e.key === "ArrowUp" || (e.ctrlKey && e.key === "p")) move(-1);
    else if (e.ctrlKey && e.key === "Home") choose(0);
    else if (e.ctrlKey && e.key === "End") choose(ordered.length - 1);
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
            setActive(null);
          }}
          onKeyDown={onKeyDown}
          placeholder="Go to a page, switch run, open a client…"
          className="h-12 min-w-0 flex-1 bg-transparent text-md text-ink outline-none placeholder:text-ink-subtle"
        />
      </div>
      <div
        ref={listRef}
        id={listId}
        role="listbox"
        aria-label="Commands"
        className="relative min-h-0 flex-1 overflow-y-auto p-2"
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
                    if (!isActive) setActive(c.id);
                  }}
                  onMouseDown={(e) => {
                    e.preventDefault();
                  }}
                  onClick={() => {
                    run(c);
                  }}
                  className={cn(
                    "flex min-h-9 cursor-pointer items-center gap-3 rounded-sm px-2 py-1.5 text-base text-ink",
                    isActive && "bg-accent-weak",
                  )}
                >
                  <span aria-hidden className="size-4 shrink-0">
                    {c.icon !== undefined && (
                      <c.icon className={cn("size-4", c.iconClass ?? "text-ink-muted")} />
                    )}
                  </span>
                  {/* What is known of it moves below the label where both do not fit. */}
                  <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3">
                    <span data-label className="max-w-full min-w-0 flex-auto truncate">
                      {c.label}
                    </span>{" "}
                    {c.detail !== undefined && (
                      <span className="max-w-full min-w-0 truncate text-sm text-ink-muted">
                        {c.detail}
                      </span>
                    )}
                  </span>{" "}
                  {c.keys !== undefined && <KeyCaps keys={c.keys} />}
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
      <KeyHints
        className="max-sm:hidden"
        hints={[
          [["↑", "↓"], "move"],
          [["Enter"], "open"],
          [["Esc"], "close"],
        ]}
      />
    </>
  );
}
