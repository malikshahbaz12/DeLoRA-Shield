/**
 * LedgerTrack: the rounds on the chain, newest first, on one line like the links of a chain, each
 * under the run it belongs to. A solid station is settled, one with a dot is under way, an empty
 * one waits for the bridge and a crossed one stopped. Selecting a round selects it on every page of
 * the console; Up and Down step through them.
 */
import { CircleAlert, X } from "lucide-react";
import { useRef, type KeyboardEvent } from "react";

import { cn } from "../../lib/cn";
import { formatClock, formatMoment } from "../../lib/format";
import { Station } from "../shared/Station";
import { roundTitle, standing, type LedgerRound } from "./ledger";

export interface RunWords {
  name: string;
  detail: string;
  title: string;
}

/** Rounds of the same run that follow each other stand under one heading. */
export function byRun(rounds: readonly LedgerRound[]): { run: string; rounds: LedgerRound[] }[] {
  const out: { run: string; rounds: LedgerRound[] }[] = [];
  for (const r of rounds) {
    const last = out.at(-1);
    if (last?.run === r.run_id) last.rounds.push(r);
    else out.push({ run: r.run_id, rounds: [r] });
  }
  return out;
}

function Item({
  r,
  chosen,
  last,
  focusable,
  onSelect,
  onKeyDown,
}: {
  r: LedgerRound;
  chosen: boolean;
  last: boolean;
  focusable: boolean;
  onSelect: () => void;
  onKeyDown: (e: KeyboardEvent) => void;
}) {
  const { state, word } = standing(r);
  return (
    <li className="relative">
      <button
        type="button"
        tabIndex={focusable ? 0 : -1}
        aria-pressed={chosen}
        onClick={onSelect}
        onKeyDown={onKeyDown}
        className={cn(
          "grid w-full grid-cols-[16px_minmax(0,1fr)_auto] items-center gap-x-2.5 px-4 py-2 text-left focus-visible:outline-offset-[-2px]",
          chosen ? "bg-accent-weak" : "hover:bg-surface-sunken",
        )}
      >
        {!last && (
          <span
            aria-hidden
            className="absolute top-4.5 -bottom-4.5 left-6 border-l border-border-strong"
          />
        )}
        <Station state={state} className="rounded-full" />
        <span className="truncate text-base font-medium">{roundTitle(r)}</span>
        <span
          className={cn(
            "flex items-center gap-1 text-xs whitespace-nowrap",
            r.outcome === "slashed"
              ? "font-medium text-block"
              : r.status === "failed"
                ? "font-medium text-quarantine"
                : r.status === "open"
                  ? "font-medium text-ink"
                  : "text-ink-muted",
          )}
        >
          {r.outcome === "slashed" && <X aria-hidden className="size-3.5" />}
          {r.status === "failed" && <CircleAlert aria-hidden className="size-3.5" />}
          {word}
        </span>
        <span className="col-span-2 col-start-2 flex justify-between gap-2 text-xs text-ink-muted">
          <span className="truncate font-mono">{r.round_id}</span>
          {r.settled_utc !== null && (
            <span title={formatMoment(r.settled_utc)} className="tabular">
              {formatClock(Date.parse(r.settled_utc))}
            </span>
          )}
        </span>
      </button>
    </li>
  );
}

export function LedgerTrack({
  rounds,
  selected,
  wordsOf,
  onSelect,
}: {
  rounds: readonly LedgerRound[];
  selected: LedgerRound | undefined;
  /** What a run is called on screen. */
  wordsOf: (run: string) => RunWords;
  onSelect: (r: LedgerRound) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const at = Math.max(0, selected === undefined ? 0 : rounds.indexOf(selected));
  const step = (e: KeyboardEvent, i: number) => {
    const to = { ArrowUp: i - 1, ArrowDown: i + 1, Home: 0, End: rounds.length - 1 }[e.key];
    const target = to === undefined ? undefined : rounds[to];
    if (to === undefined || target === undefined) return;
    e.preventDefault();
    onSelect(target);
    box.current?.querySelectorAll("button")[to]?.focus();
  };
  return (
    <div
      ref={box}
      role="group"
      aria-label="Rounds on the chain"
      className="relative max-h-72 overflow-y-auto pb-2 min-[1280px]:max-h-[640px]"
    >
      {byRun(rounds).map((group) => {
        const words = wordsOf(group.run);
        return (
          <section key={`${group.run}/${group.rounds[0]?.round_id ?? ""}`}>
            <h3 title={words.title} className="px-4 pt-3 pb-1 text-xs leading-4 text-ink-muted">
              <span className="block truncate font-medium text-ink">{words.name}</span>
              {words.detail !== "" && <span className="block truncate">{words.detail}</span>}
            </h3>
            <ol>
              {group.rounds.map((r, n) => {
                const i = rounds.indexOf(r);
                return (
                  <Item
                    key={r.round_id}
                    r={r}
                    chosen={r === selected}
                    last={n === group.rounds.length - 1}
                    focusable={i === at}
                    onSelect={() => {
                      onSelect(r);
                    }}
                    onKeyDown={(e) => {
                      step(e, i);
                    }}
                  />
                );
              })}
            </ol>
          </section>
        );
      })}
    </div>
  );
}
