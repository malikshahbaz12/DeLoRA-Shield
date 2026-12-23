/**
 * Keeps up with runs that are still going. While the newest round of the selected run is on
 * screen, the next one takes its place by itself. Nothing moves while the reader looks at an older
 * round or has a client or a record open; the new round is offered instead. A new round of another
 * run is only ever offered. Mounted once, beside the run and round pickers.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import { keys, useExperiments } from "../api/queries";
import { useRouterAtRest } from "./useRouterAtRest";
import type { ShellRun } from "./useShellRun";

export interface NewerRound {
  exp: string;
  /** Null for another run, which opens at its newest round. */
  round: string | null;
}

export function latestWithResult(
  rounds: readonly Pick<Schemas["RoundSummary"], "round_id" | "result_available">[],
): string | undefined {
  return rounds.filter((r) => r.result_available).at(-1)?.round_id;
}

/** The run, other than `exp`, that has gained a round result since `before`; the latest one first. */
export function runWithNews(
  before: ReadonlyMap<string, number>,
  items: readonly Schemas["ExperimentSummary"][],
  exp: string | null,
): string | undefined {
  // Detection Lab and Studio runs report on their own pages, round by round.
  return items
    .filter((e) => !e.lab && e.id !== exp && e.rounds_with_result > (before.get(e.id) ?? 0))
    .sort((a, b) => (b.last_run_utc ?? "").localeCompare(a.last_run_utc ?? ""))[0]?.id;
}

export function useRoundFollower(sel: ShellRun) {
  const client = useQueryClient();
  const [params] = useSearchParams();
  const [news, setNews] = useState<NewerRound | null>(null);
  const [followed, setFollowed] = useState<string | null>(null);
  const reading = params.has("client") || params.has("line");
  const { exp, round, ready, setRound, open } = sel;

  const latest = latestWithResult(sel.rounds);
  const seen = useRef<{ exp: string | null; latest: string | undefined } | null>(null);
  const atRest = useRouterAtRest();
  useEffect(() => {
    // Moving on now would take back the reader's click on another page: it moves on there.
    if (!ready || exp === null || !atRest()) return;
    const before = seen.current;
    seen.current = { exp, latest };
    if (before?.exp !== exp || latest === undefined || latest === before.latest) return;
    if (round === latest) {
      // It was on screen while it ran, as "no result yet".
      void client.invalidateQueries({ queryKey: keys.round(exp, latest) });
    } else if (round === before.latest && !reading) {
      setRound(latest, { replace: true });
      setFollowed(latest);
    } else {
      setNews({ exp, round: latest });
    }
  }, [atRest, client, exp, latest, reading, ready, round, setRound]);

  const items = useExperiments().data?.items;
  const counts = useRef<Map<string, number> | null>(null);
  useEffect(() => {
    if (items === undefined) return;
    const before = counts.current;
    counts.current = new Map(items.map((e) => [e.id, e.rounds_with_result]));
    const other = before === null ? undefined : runWithNews(before, items, exp);
    if (other !== undefined) setNews({ exp: other, round: null });
  }, [items, exp]);

  // A round is news on its own run's page; from another run, the run itself is.
  const newer = news !== null && news.exp !== exp ? { exp: news.exp, round: null } : news;
  const reached = newer?.exp === exp && (newer.round === null || newer.round === round);
  return {
    newer: reached ? null : newer,
    /** The round the page last moved to by itself, for screen readers. */
    followed,
    view: () => {
      if (newer === null) return;
      if (newer.round === null) open(newer.exp);
      else setRound(newer.round);
    },
  };
}
