/**
 * The names people gave to their Studio sessions and live runs, by the id of the run. A list is
 * asked for only when one of the runs can be in it.
 */
import { useMemo } from "react";

import type { Schemas } from "../api/client";
import { useLiveRuns } from "../api/live";
import { useStudioSessions, useSystem } from "../api/queries";

type Run = Pick<Schemas["ExperimentSummary"], "experiment">;

export function useRunNames(runs: readonly Run[], wanted = true): ReadonlyMap<string, string> {
  const some = (experiment: string) => wanted && runs.some((r) => r.experiment === experiment);
  const studioOn = useSystem().data?.lab_enabled === true;
  const sessions = useStudioSessions(some("studio") && studioOn).data?.items;
  const live = useLiveRuns({ enabled: some("live"), poll: false }).data?.items;
  return useMemo(() => {
    const names = new Map<string, string>();
    for (const { experiment_id: run, name } of [...(sessions ?? []), ...(live ?? [])])
      if (run !== null) names.set(run, name);
    return names;
  }, [sessions, live]);
}
