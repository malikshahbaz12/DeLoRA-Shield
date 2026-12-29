/**
 * What a page about a run lacks: there are no runs, the address names a run or a round that the API
 * does not know, or the run has not had its first round. Null when there is something to show, and
 * while the answers are on their way. components/round/MissingRunPage.tsx says it in words.
 */
import type { ApiError } from "../api/client";
import type { RunSelection } from "./useRunSelection";

/** What a query has answered so far. */
interface Answer<T> {
  data: T | undefined;
  error: ApiError | null;
}
type ListAnswer = Answer<{ items: readonly unknown[] }>;

export interface RunLook {
  /** The run and the round on screen (useRunSelection). */
  exp: string | null;
  round: string | null;
  /** The list of runs, and the rounds of this one. */
  runs: ListAnswer;
  rounds: ListAnswer;
  /** Why the round itself could not be read, on the pages that show one. */
  asked: ApiError | null;
}

export type MissingRun =
  /** No runs at all, or none that has a verdict yet. */
  | { kind: "none" | "unjudged" }
  | { kind: "failed"; error: ApiError }
  /** A Studio session or a live run before its first round; it may also have been deleted. */
  | { kind: "session" | "live"; id: string; run: string }
  | { kind: "unknown" | "no-rounds"; run: string }
  | { kind: "unknown-round"; run: string; round: string };

/** The id of a Studio session's run, and of a live run's: the folder, then the id of its owner. */
const OWNED = /^(studio|live)--(.+)$/;

export function missingRun({ exp, round, runs, rounds, asked }: RunLook): MissingRun | null {
  if (exp === null) {
    // The newest run with a verdict would have been chosen.
    if (runs.data !== undefined)
      return { kind: runs.data.items.length === 0 ? "none" : "unjudged" };
    return runs.error === null ? null : { kind: "failed", error: runs.error };
  }
  if (rounds.data === undefined) {
    if (rounds.error === null) return null;
    // A round that the address names can be read without the list of all rounds.
    if (rounds.error.status !== 404)
      return round === null ? { kind: "failed", error: rounds.error } : null;
  } else if (rounds.data.items.length > 0) {
    // Every other fault of a round is said where the round would be.
    return round !== null && asked?.slug === "unknown-round"
      ? { kind: "unknown-round", run: exp, round }
      : null;
  }
  const [, owner, id] = OWNED.exec(exp) ?? [];
  if (id !== undefined) return { kind: owner === "live" ? "live" : "session", id, run: exp };
  if (rounds.data !== undefined) return { kind: "no-rounds", run: exp };
  return runs.data?.items.length === 0 ? { kind: "none" } : { kind: "unknown", run: exp };
}

/** The same for the run in the address; `shown` is the query of its round, on a page that has one. */
export const missingFor = (sel: RunSelection, shown?: Answer<unknown>): MissingRun | null =>
  missingRun({
    exp: sel.exp,
    round: sel.round,
    runs: sel.experiments,
    rounds: sel.roundsQuery,
    asked: shown?.data === undefined ? (shown?.error ?? null) : null,
  });
