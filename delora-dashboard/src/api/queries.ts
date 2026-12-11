/**
 * One TanStack Query hook per API endpoint (I-16). Components read data only through these hooks.
 *
 * Stale times (how long a response is served without refetching):
 *
 * | hook                    | stale time | why                                                  |
 * |-------------------------|-----------:|------------------------------------------------------|
 * | useHealth               |       10 s | liveness probe                                       |
 * | useSystem               |       30 s | versions and run mode change only on restart         |
 * | useChainStatus          |       30 s | configuration; changes only on restart               |
 * | useExperiments          |       10 s | new runs appear while experiments are running        |
 * | useRounds               |       10 s | rounds are appended while a run is in progress       |
 * | useRound                |       10 s | same cadence as rounds                               |
 * | useClients              |       10 s | same cadence as rounds                               |
 * | useClientHistory        |       10 s | grows by one point per round                         |
 * | useAudit                |       10 s | the audit log is append-only                         |
 * | useProjection           |      5 min | a finished round's projection never changes          |
 * | useEvaluation           |      5 min | labels of a finished simulated round never change    |
 * | useResults              |      5 min | aggregates of finished experiments                   |
 * | usePolicies / usePolicy |      5 min | policy files are versioned and immutable             |
 * | useLabJobs / useLabJob  |        2 s | job progress; the events stream also invalidates it  |
 *
 * Errors are always ApiError (src/api/client.ts), carrying the request id.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./client";
import type { operations } from "./schema";

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
/** /system is re-polled this often to detect the API going away or coming back. */
export const SYSTEM_POLL_MS = 15 * SECOND;

export const STALE = {
  health: 10 * SECOND,
  system: 30 * SECOND,
  chain: 30 * SECOND,
  experiments: 10 * SECOND,
  rounds: 10 * SECOND,
  clients: 10 * SECOND,
  history: 10 * SECOND,
  audit: 10 * SECOND,
  projection: 5 * MINUTE,
  evaluation: 5 * MINUTE,
  results: 5 * MINUTE,
  policies: 5 * MINUTE,
  lab: 2 * SECOND,
} as const;

export type AuditQuery = NonNullable<operations["listAudit"]["parameters"]["query"]>;
export type LabJobRequest =
  operations["createLabJob"]["requestBody"]["content"]["application/json"];

/** Query keys, shared with the events client so it can invalidate exactly what changed. */
export const keys = {
  health: () => ["health"] as const,
  system: () => ["system"] as const,
  chain: () => ["chain"] as const,
  experiments: () => ["experiments"] as const,
  experiment: (exp: string) => ["experiment", exp] as const,
  rounds: (exp: string) => ["experiment", exp, "rounds"] as const,
  round: (exp: string, round: string) => ["experiment", exp, "round", round] as const,
  clients: (exp: string, round: string) => ["experiment", exp, "round", round, "clients"] as const,
  projection: (exp: string, round: string) =>
    ["experiment", exp, "round", round, "projection"] as const,
  evaluation: (exp: string, round: string) =>
    ["experiment", exp, "round", round, "evaluation"] as const,
  history: (exp: string, client: string) => ["experiment", exp, "history", client] as const,
  audit: (exp: string, query: AuditQuery) => ["experiment", exp, "audit", query] as const,
  results: () => ["results"] as const,
  policies: () => ["policies"] as const,
  policy: (version: string) => ["policies", version] as const,
  labJobs: () => ["lab", "jobs"] as const,
  labJob: (id: string) => ["lab", "jobs", id] as const,
};

const enabledFor = (...ids: (string | null | undefined)[]): boolean =>
  ids.every((id) => typeof id === "string" && id !== "");

export function useHealth() {
  return useQuery({
    queryKey: keys.health(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/health", { signal })),
    staleTime: STALE.health,
  });
}

export function useSystem() {
  return useQuery({
    queryKey: keys.system(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/system", { signal })),
    staleTime: STALE.system,
    // Also the API liveness probe behind the offline banner: poll so recovery is noticed.
    refetchInterval: SYSTEM_POLL_MS,
  });
}

export function useChainStatus() {
  return useQuery({
    queryKey: keys.chain(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/chain/status", { signal })),
    staleTime: STALE.chain,
  });
}

export function useExperiments() {
  return useQuery({
    queryKey: keys.experiments(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/experiments", { signal })),
    staleTime: STALE.experiments,
  });
}

export function useRounds(exp: string | null | undefined) {
  return useQuery({
    queryKey: keys.rounds(exp ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds", {
          params: { path: { experiment_id: exp ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.rounds,
    enabled: enabledFor(exp),
  });
}

export function useRound(exp: string | null | undefined, round: string | null | undefined) {
  return useQuery({
    queryKey: keys.round(exp ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}", {
          params: { path: { experiment_id: exp ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.rounds,
    enabled: enabledFor(exp, round),
  });
}

export function useClients(exp: string | null | undefined, round: string | null | undefined) {
  return useQuery({
    queryKey: keys.clients(exp ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}/clients", {
          params: { path: { experiment_id: exp ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.clients,
    enabled: enabledFor(exp, round),
  });
}

export function useProjection(exp: string | null | undefined, round: string | null | undefined) {
  return useQuery({
    queryKey: keys.projection(exp ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}/projection", {
          params: { path: { experiment_id: exp ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.projection,
    enabled: enabledFor(exp, round),
  });
}

/**
 * Simulation ground truth (ADR-006). Only exists for runs whose manifest says simulated=true; a
 * 404 is the normal answer otherwise, so it is not retried.
 */
export function useEvaluation(
  exp: string | null | undefined,
  round: string | null | undefined,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: keys.evaluation(exp ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}/evaluation", {
          params: { path: { experiment_id: exp ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.evaluation,
    enabled: enabledFor(exp, round) && (options.enabled ?? true),
    retry: (count, error) => error.status !== 404 && count < 2,
  });
}

export function useClientHistory(
  exp: string | null | undefined,
  client: string | null | undefined,
) {
  return useQuery({
    queryKey: keys.history(exp ?? "", client ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/clients/{client_id}/history", {
          params: { path: { experiment_id: exp ?? "", client_id: client ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.history,
    enabled: enabledFor(exp, client),
  });
}

export function useAudit(exp: string | null | undefined, query: AuditQuery = {}) {
  return useQuery({
    queryKey: keys.audit(exp ?? "", query),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/audit", {
          params: { path: { experiment_id: exp ?? "" }, query },
          signal,
        }),
      ),
    staleTime: STALE.audit,
    enabled: enabledFor(exp),
  });
}

export function useResults() {
  return useQuery({
    queryKey: keys.results(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/results", { signal })),
    staleTime: STALE.results,
  });
}

export function usePolicies() {
  return useQuery({
    queryKey: keys.policies(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/policies", { signal })),
    staleTime: STALE.policies,
  });
}

export function usePolicy(version: string | null | undefined) {
  return useQuery({
    queryKey: keys.policy(version ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/policies/{version}", {
          params: { path: { version: version ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.policies,
    enabled: enabledFor(version),
  });
}

/** Lab jobs. A 403 means the lab is disabled on this API (DELORA_LAB_ENABLED=1 turns it on). */
export function useLabJobs() {
  return useQuery({
    queryKey: keys.labJobs(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/lab/jobs", { signal })),
    staleTime: STALE.lab,
    retry: (count, error) => error.status !== 403 && count < 2,
  });
}

export function useLabJob(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.labJob(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/lab/jobs/{job_id}", { params: { path: { job_id: id ?? "" } }, signal }),
      ),
    staleTime: STALE.lab,
    enabled: enabledFor(id),
  });
}

export function useCreateLabJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: LabJobRequest) => unwrap(api.POST("/api/v1/lab/jobs", { body })),
    onSettled: () => client.invalidateQueries({ queryKey: keys.labJobs() }),
  });
}

export function useCancelLabJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/lab/jobs/{job_id}", { params: { path: { job_id: id } } })),
    onSettled: () => client.invalidateQueries({ queryKey: keys.labJobs() }),
  });
}
