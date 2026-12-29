/**
 * The selected experiment and round, held in the URL (?exp=&round=) so every view is shareable
 * and the back button works. When the URL names nothing, the most recent experiment run that has
 * results (not a lab run) and its latest round with a result are chosen and written into the URL.
 * A Studio page shows a run of its own (app/useShellRun.ts): there nothing is chosen or written.
 */
import { useCallback, useEffect, useMemo } from "react";
import { useLocation, useSearchParams, type NavigateOptions } from "react-router";

import type { Schemas } from "../api/client";
import { useExperiments, useRounds } from "../api/queries";
import { useAskAgain } from "./askAgain";
import { studioPage } from "./studioPage";
import { useRouterAtRest } from "./useRouterAtRest";

type Experiment = Schemas["ExperimentSummary"];
type RoundSummary = Schemas["RoundSummary"];

export function defaultExperiment(items: readonly Experiment[]): Experiment | undefined {
  const withResults = items.filter((e) => e.rounds_with_result > 0);
  const pool =
    withResults.filter((e) => !e.lab).length > 0 ? withResults.filter((e) => !e.lab) : withResults;
  return [...pool].sort(
    (a, b) =>
      (b.last_run_utc ?? "").localeCompare(a.last_run_utc ?? "") || a.id.localeCompare(b.id),
  )[0];
}

export function defaultRound(items: readonly RoundSummary[]): RoundSummary | undefined {
  const withResult = items.filter((r) => r.result_available);
  return withResult.at(-1) ?? items.at(-1);
}

const NO_ROUNDS: readonly RoundSummary[] = [];

export const UNLISTED_RETRY_MS = 2_000;
const UNLISTED_RETRIES = 15;

/** What the address names; `?exp=` without a value names nothing. */
function named(params: URLSearchParams, key: "exp" | "round"): string | null {
  const value = params.get(key);
  return value === "" ? null : value;
}

export type RunSelection = ReturnType<typeof useRunSelection>;

export function useRunSelection() {
  const [params, setParams] = useSearchParams();
  const ownRun = studioPage(useLocation().pathname) !== null;
  const experiments = useExperiments();
  const expParam = ownRun ? null : named(params, "exp");
  const roundParam = ownRun ? null : named(params, "round");

  const fallbackExp = useMemo(
    () => (ownRun ? undefined : defaultExperiment(experiments.data?.items ?? [])?.id),
    [experiments.data, ownRun],
  );
  const exp = expParam ?? fallbackExp ?? null;
  const rounds = useRounds(exp);
  const fallbackRound = useMemo(
    () => defaultRound(rounds.data?.items ?? [])?.round_id,
    [rounds.data],
  );
  const round = roundParam ?? fallbackRound ?? null;

  // Writing defaults during a navigation would cancel it or undo it (seen as "New scenario"
  // landing back on /studio, and as an old Detection Lab link losing its tab).
  const atRest = useRouterAtRest();

  // A link to a run that has just been written (a lab job's "Open in Overview") can arrive before
  // the API's run index lists it: refetch the list every UNLISTED_RETRY_MS, for at most
  // UNLISTED_RETRIES tries, until the run appears (its provenance banner depends on it).
  const unlisted =
    expParam !== null &&
    experiments.data !== undefined &&
    !experiments.data.items.some((e) => e.id === expParam);
  const { refetch: refetchExperiments } = experiments;
  useEffect(() => {
    if (!unlisted) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      tries += 1;
      if (tries > UNLISTED_RETRIES) window.clearInterval(timer);
      else void refetchExperiments({ cancelRefetch: false }); // a slow answer may arrive
    }, UNLISTED_RETRY_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [unlisted, refetchExperiments]);

  // The first round of a run can be written while its page is open: a list that is newer than the
  // "no such run" and names the run is a reason to ask for its rounds again.
  const { refetch: refetchRounds } = rounds;
  const appeared =
    rounds.data === undefined &&
    rounds.error?.status === 404 &&
    experiments.dataUpdatedAt > rounds.errorUpdatedAt &&
    experiments.data?.items.some((e) => e.id === exp) === true;
  useEffect(() => {
    if (appeared) void refetchRounds();
  }, [appeared, refetchRounds]);
  const roundItems = rounds.data?.items ?? NO_ROUNDS;
  useAskAgain(exp, roundItems, rounds.dataUpdatedAt);

  // Write chosen defaults into the URL (replace, so Back does not bounce).
  useEffect(() => {
    if (!atRest()) return;
    if ((expParam === null && exp !== null) || (roundParam === null && round !== null)) {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (exp !== null) next.set("exp", exp);
          if (round !== null && (expParam === null || expParam === exp)) next.set("round", round);
          return next;
        },
        { replace: true },
      );
    }
  }, [exp, round, expParam, roundParam, setParams, atRest]);

  /** Shows a run, at its newest round with a result when none is named. */
  const open = useCallback(
    (id: string, roundId?: string) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.set("exp", id);
        if (roundId === undefined) next.delete("round");
        else next.set("round", roundId);
        // They name something of the run before: a client, a page and a line of its audit log.
        for (const key of ["client", "cursor", "line"]) next.delete(key);
        return next;
      });
    },
    [setParams],
  );

  const setRound = useCallback(
    (id: string, options?: NavigateOptions) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.set("round", id);
        return next;
      }, options);
    },
    [setParams],
  );

  const experiment = experiments.data?.items.find((e) => e.id === exp);
  const roundIndex = roundItems.findIndex((r) => r.round_id === round);
  const roundSummary = roundIndex >= 0 ? roundItems[roundIndex] : undefined;

  return {
    exp,
    round,
    experiment,
    roundSummary,
    rounds: roundItems,
    roundIndex,
    experiments,
    roundsQuery: rounds,
    open,
    setRound,
    prevRound: roundIndex > 0 ? roundItems[roundIndex - 1]?.round_id : undefined,
    nextRound:
      roundIndex >= 0 && roundIndex < roundItems.length - 1
        ? roundItems[roundIndex + 1]?.round_id
        : undefined,
  };
}

/** Query string that keeps the current run selection when navigating between pages. */
export function useSelectionSearch(): string {
  const [params] = useSearchParams();
  const keep = new URLSearchParams();
  for (const key of ["exp", "round"]) {
    const v = params.get(key);
    if (v !== null) keep.set(key, v);
  }
  const s = keep.toString();
  return s === "" ? "" : `?${s}`;
}

/**
 * How the updates were made, for the top bar: Trained (real LoRA training, simulator included),
 * Synthetic (lab generator), Lab (lab, real mode). The manifest of a round says it, so before the
 * first one it is not known.
 */
export function runModeOf(
  experiment: Experiment | undefined,
): "Trained" | "Synthetic" | "Lab" | null {
  if (experiment?.last_run_utc == null) return null;
  if (experiment.lab) return experiment.lab_mode === "synthetic" ? "Synthetic" : "Lab";
  return "Trained";
}

/** The client opened in the drawer, held in ?client= (null when closed). */
export function useSelectedClient(): [string | null, (id: string | null) => void] {
  const [params, setParams] = useSearchParams();
  const set = useCallback(
    (id: string | null) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        if (id === null) next.delete("client");
        else next.set("client", id);
        return next;
      });
    },
    [setParams],
  );
  return [params.get("client"), set];
}
