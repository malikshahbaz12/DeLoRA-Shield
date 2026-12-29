/**
 * RoundStrip: the rounds of the selected run side by side, each a column that shows how its
 * clients divided. It is also the way through the run: a column opens its round, and Left and
 * Right step. A round without verdicts is a dashed outline; one that is still running fills up as
 * soon as the API reports its verdicts.
 *
 * Shown for runs of two rounds or more; the latest SHOWN rounds of a longer run.
 */
import { useRef, type KeyboardEvent } from "react";

import type { useRunSelection } from "../../app/useRunSelection";
import type { ShellRound } from "../../app/useShellRun";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { VERDICTS } from "../../lib/verdicts";
import { verdictParts, verdictWords } from "../shared/VerdictBar";

const SHOWN = 56;

/** "round-003: 6 allowed, 2 quarantined", or that it has no verdicts. */
export function roundName(r: ShellRound): string {
  if (!r.result_available || !r.verdict_counts) return `${r.round_id}: no verdicts`;
  // An arm of a comparison without the firewall has clients but no verdicts.
  return `${r.round_id}: ${verdictWords(r.verdict_counts) || `${formatCount(r.n_clients)} clients`}`;
}

export function RoundStrip({ sel }: { sel: ReturnType<typeof useRunSelection> }) {
  const group = useRef<HTMLDivElement>(null);
  if (sel.rounds.length < 2) return null;
  const rounds = sel.rounds.slice(-SHOWN);
  const most = Math.max(1, ...rounds.map((r) => r.n_clients ?? 0));
  const current = Math.max(
    0,
    rounds.findIndex((r) => r.round_id === sel.round),
  );
  const step = (e: KeyboardEvent, i: number) => {
    const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: rounds.length - 1 }[e.key];
    const target = to === undefined ? undefined : rounds[to];
    if (to === undefined || target === undefined) return;
    e.preventDefault();
    sel.setRound(target.round_id);
    group.current?.querySelectorAll("button")[to]?.focus();
  };
  const at = sel.rounds.findIndex((r) => r.round_id === sel.round);
  return (
    <div className="flex items-end gap-3">
      {at >= 0 && (
        <span className="pb-1 text-sm whitespace-nowrap text-ink-muted tabular">
          Round {formatCount(at + 1)} of {formatCount(sel.rounds.length)}
        </span>
      )}
      <div ref={group} role="group" aria-label="Rounds of this run" className="flex h-12 items-end">
        {rounds.map((r, i) => {
          const done = r.result_available && r.verdict_counts;
          const height = `${String((100 * (r.n_clients ?? most)) / most)}%`;
          return (
            <button
              key={r.round_id}
              type="button"
              tabIndex={i === current ? 0 : -1}
              aria-pressed={r.round_id === sel.round}
              aria-label={roundName(r)}
              title={roundName(r)}
              onClick={() => {
                sel.setRound(r.round_id);
              }}
              onKeyDown={(e) => {
                step(e, i);
              }}
              className={cn(
                "with-marks flex h-12 flex-col justify-end border-b-2 px-px pb-0.5",
                rounds.length <= 16 ? "w-6" : rounds.length <= 32 ? "w-3" : "w-2",
                r.round_id === sel.round
                  ? "border-accent"
                  : "border-transparent hover:border-border-strong",
              )}
            >
              {done ? (
                <span className="flex animate-fade flex-col-reverse gap-px" style={{ height }}>
                  {verdictParts(r.verdict_counts ?? {}).map((p) => (
                    <span
                      key={p.verdict}
                      style={{
                        flexGrow: p.n,
                        backgroundColor: `var(${p.verdict === "ALLOW" ? "--ds-border-strong" : VERDICTS[p.verdict].cssVar})`,
                      }}
                      className="min-h-0.5 basis-0"
                    />
                  ))}
                </span>
              ) : (
                <span className="border border-dashed border-ink-subtle" style={{ height }} />
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
