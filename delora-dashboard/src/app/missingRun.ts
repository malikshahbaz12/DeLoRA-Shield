/**
 * What a page about a run lacks: there are no runs, the address names a run or a round that the API
 * does not know, the run has not had its first round, or the round has no verdicts. Null when there
 * is something to show, and while the answers are on their way. components/round/RunPage.tsx says it
 * in words.
 */
import type { ApiError, Schemas } from "../api/client";
import { contradicts } from "./askAgain";
import type { RunSelection } from "./useRunSelection";

/** What a query has answered so far. */
interface Answer<T> {
  data: T | undefined;
  error: ApiError | null;
}
type Listed = Pick<Schemas["RoundSummary"], "round_id" | "result_available">;

export interface RunLook {
  /** The run and the round on screen (useRunSelection). */
  exp: string | null;
  round: string | null;
  /** The list of runs, and the rounds of this one. */
  runs: Answer<{ items: readonly unknown[] }>;
  rounds: Answer<{ items: readonly Listed[] }>;
  /** Why what the page shows of the round, or of the run, could not be read. */
  asked: ApiError | null;
  /** The list of rounds is newer and says otherwise, so it is being asked for again (askAgain.ts). */
  outdated: boolean;
  /** The page shows the verdicts of the round. */
  verdicts: boolean;
}

export type MissingRun =
  /** Only the answer: what there is of the run has been written since the page asked. */
  | { kind: "reading" }
  /** No runs at all, or none that has a verdict yet. */
  | { kind: "none" | "unjudged" }
  | { kind: "failed"; error: ApiError }
  /** A Studio session or a live run before its first round; it may also have been deleted. */
  | { kind: "session" | "live"; id: string; run: string }
  | { kind: "unknown" | "no-rounds"; run: string }
  | { kind: "unknown-round"; run: string; round: string }
  /** The round, or any round of the run; `round` can say why. Null while the list is on its way. */
  | { kind: "no-verdicts"; of: "round" | "run"; run: string; round: string | null };

/** The id of a Studio session's run, and of a live run's: the folder, then the id of its owner. */
const OWNED = /^(studio|live)--(.+)$/;

/** The Studio session or the live run behind a run. */
export function runOwner(run: string | null): { kind: "session" | "live"; id: string } | null {
  const [, folder, id] = OWNED.exec(run ?? "") ?? [];
  return id === undefined ? null : { kind: folder === "live" ? "live" : "session", id };
}

export function missingRun({
  exp,
  round,
  runs,
  rounds,
  asked,
  outdated,
  verdicts,
}: RunLook): MissingRun | null {
  if (exp === null) {
    // The newest run with a verdict would have been chosen.
    if (runs.data !== undefined)
      return { kind: runs.data.items.length === 0 ? "none" : "unjudged" };
    return runs.error === null ? null : { kind: "failed", error: runs.error };
  }
  // The list knows whether a round was judged; until it is there, the round's own answer says it.
  const all = rounds.data?.items;
  const listed = all?.find((r) => r.round_id === round);
  const judged = listed?.result_available ?? asked?.slug !== "round-result-missing";
  if (verdicts && round !== null && !judged)
    return { kind: "no-verdicts", of: "round", run: exp, round };
  if (outdated) return { kind: "reading" };
  if (asked?.slug === "audit-missing" && (all ? all.length > 0 : rounds.error === null))
    return { kind: "no-verdicts", of: "run", run: exp, round: all?.at(-1)?.round_id ?? null };
  if (all === undefined) {
    // Whether there is such a run is for the list to say, and it is on its way.
    if (rounds.error === null)
      return asked?.slug === "unknown-experiment" ? { kind: "reading" } : null;
    // A round that the address names can be read without the list of all rounds.
    if (rounds.error.status !== 404)
      return round === null ? { kind: "failed", error: rounds.error } : null;
  } else if (all.length > 0) {
    // Every other fault of a round is said where the round would be.
    return round !== null && asked?.slug === "unknown-round"
      ? { kind: "unknown-round", run: exp, round }
      : null;
  }
  const owner = runOwner(exp);
  if (owner !== null) return { ...owner, run: exp };
  if (all !== undefined) return { kind: "no-rounds", run: exp };
  return runs.data?.items.length === 0 ? { kind: "none" } : { kind: "unknown", run: exp };
}

/** The same for the run in the address; `shown` is the query of what the page shows of it. */
export function missingFor(
  sel: RunSelection,
  shown: Answer<unknown> & { errorUpdatedAt: number },
  { verdicts = false }: { verdicts?: boolean } = {},
): MissingRun | null {
  const asked = shown.data === undefined ? shown.error : null;
  return missingRun({
    exp: sel.exp,
    round: sel.round,
    runs: sel.experiments,
    rounds: sel.roundsQuery,
    asked,
    outdated:
      asked !== null &&
      shown.errorUpdatedAt < sel.roundsQuery.dataUpdatedAt &&
      contradicts(sel.rounds, asked.slug, sel.round),
    verdicts,
  });
}
