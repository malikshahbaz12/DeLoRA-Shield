/** Live runs: nodes on other computers (ADR-023). Read every 2 s while something can change. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./client";
import type { ApiError, Schemas } from "./client";
import { pollEvery } from "./pause";

export type LiveRun = Schemas["LiveRunSummary"];
export type LiveRunDetail = Schemas["LiveRunDetail"];
export type LiveNode = Schemas["LiveNodeOut"];
export type LiveNodeKey = Schemas["LiveNodeKey"];

export const LIVE_API = "/api/v1/live/runs";
const POLL_MS = 2_000;
const CHANGING: ReadonlySet<LiveRun["status"]> = new Set(["preparing", "open", "judging"] as const);

export const isRunning = (run: Pick<LiveRun, "status">) => CHANGING.has(run.status);

const liveKeys = {
  all: ["live"] as const,
  runs: () => ["live", "runs"] as const,
  run: (id: string) => ["live", "runs", id] as const,
};

interface Reading {
  enabled?: boolean;
  /** False for a page that only needs the names. */
  poll?: boolean;
}

export function useLiveRuns({ enabled = true, poll = true }: Reading = {}) {
  return useQuery({
    queryKey: liveKeys.runs(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/live/runs", { signal })),
    staleTime: POLL_MS,
    enabled,
    refetchInterval: (query) =>
      poll && query.state.data?.items.some(isRunning) === true ? pollEvery(POLL_MS)() : false,
  });
}

export function useLiveRun(id: string | null, { poll = true }: Pick<Reading, "poll"> = {}) {
  return useQuery({
    queryKey: liveKeys.run(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/live/runs/{run_id}", { params: { path: { run_id: id ?? "" } }, signal }),
      ),
    staleTime: POLL_MS,
    enabled: id !== null,
    refetchInterval: (query) =>
      poll && query.state.data !== undefined && isRunning(query.state.data)
        ? pollEvery(POLL_MS)()
        : false,
  });
}

function useLiveChange<V, R>(change: (v: V) => Promise<R>) {
  const client = useQueryClient();
  return useMutation<R, ApiError, V>({
    mutationFn: change,
    onSettled: () => client.invalidateQueries({ queryKey: liveKeys.all }),
  });
}

export const useCreateLiveRun = () =>
  useLiveChange((body: Schemas["LiveRunIn"]) => unwrap(api.POST("/api/v1/live/runs", { body })));

export const useAddLiveNode = (runId: string) =>
  useLiveChange((nodeId: string) =>
    unwrap(
      api.POST("/api/v1/live/runs/{run_id}/nodes", {
        params: { path: { run_id: runId } },
        body: { node_id: nodeId },
      }),
    ),
  );

export const useRevokeLiveNode = (runId: string) =>
  useLiveChange((nodeId: string) =>
    unwrap(
      api.DELETE("/api/v1/live/runs/{run_id}/nodes/{node_id}", {
        params: { path: { run_id: runId, node_id: nodeId } },
      }),
    ),
  );

export const useCloseLiveRound = (runId: string) =>
  useLiveChange<undefined, Schemas["LiveRunDetail"]>(() =>
    unwrap(api.POST("/api/v1/live/runs/{run_id}/close", { params: { path: { run_id: runId } } })),
  );

export const useStopLiveRun = (runId: string) =>
  useLiveChange<undefined, Schemas["LiveRunDetail"]>(() =>
    unwrap(api.POST("/api/v1/live/runs/{run_id}/stop", { params: { path: { run_id: runId } } })),
  );
