/**
 * One TanStack Query hook per API endpoint (I-16). Components read data only through these hooks.
 *
 * What is on screen stays current by itself: events refetch what they changed (events.ts), and
 * EventsProvider asks again on a timer in case an event was missed or the socket is down. The
 * stale times below only decide whether opening a page again refetches:
 *
 * | hook                    | stale time | why                                                  |
 * |-------------------------|-----------:|------------------------------------------------------|
 * | useHealth               |       10 s | liveness probe                                       |
 * | useSystem               |       30 s | versions and run mode change only on restart         |
 * | useChainStatus          |       30 s | the contracts; changes with a new deployment         |
 * | useChainRounds, …Round, |        2 s | the bridge reports every step; events invalidate     |
 * | useChainSlashes         |            |                                                      |
 * | useCapabilities         |       10 s | features change on restart; worker liveness changes  |
 * | useExperiments          |       10 s | new runs appear while experiments are running        |
 * | useRounds               |       10 s | rounds are appended while a run is in progress       |
 * | useRound                |       10 s | same cadence as rounds                               |
 * | useClients              |       10 s | same cadence as rounds                               |
 * | useClientHistory        |       10 s | grows by one point per round                         |
 * | useAudit                |       10 s | the audit log is append-only                         |
 * | useLineage              |       10 s | grows by one model per round                         |
 * | useProjection           |      5 min | a finished round's projection never changes          |
 * | useEvaluation           |      5 min | labels of a finished simulated round never change    |
 * | useRunAttacks           |       10 s | a running session adds a round at a time             |
 * | useResults              |      5 min | aggregates of finished experiments                   |
 * | usePolicies / usePolicy |      5 min | policy files are versioned and immutable             |
 * | useLabJobs / useLabJob  |        2 s | job progress; the events stream also invalidates it  |
 * | useProbes               |        2 s | polled every 1 s while a probe is queued or running  |
 * | Studio scenarios/presets|       10 s | edited only from the console                          |
 * | Studio sessions/results |        2 s | rounds land while a session runs; events invalidate  |
 *
 * Errors are always ApiError (src/api/client.ts), carrying the request id.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { api, apiBaseUrl, ApiError, offlineError, toApiError, unwrap } from "./client";
import type { Schemas } from "./client";
import { pollEvery } from "./pause";
import type { operations } from "./schema";

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
/** /system is re-polled this often to detect the API going away or coming back. */
export const SYSTEM_POLL_MS = 15 * SECOND;

export const STALE = {
  health: 10 * SECOND,
  system: 30 * SECOND,
  chain: 30 * SECOND,
  ledger: 2 * SECOND,
  capabilities: 10 * SECOND,
  readiness: 10 * SECOND,
  systemStatus: 10 * SECOND,
  experiments: 10 * SECOND,
  rounds: 10 * SECOND,
  clients: 10 * SECOND,
  attacks: 10 * SECOND,
  history: 10 * SECOND,
  audit: 10 * SECOND,
  lineage: 10 * SECOND,
  projection: 5 * MINUTE,
  evaluation: 5 * MINUTE,
  results: 5 * MINUTE,
  policies: 5 * MINUTE,
  lab: 2 * SECOND,
  probe: 2 * SECOND,
  studio: 10 * SECOND,
  session: 2 * SECOND,
} as const;

export type AuditQuery = NonNullable<operations["listAudit"]["parameters"]["query"]>;
export type LabJobRequest =
  operations["createLabJob"]["requestBody"]["content"]["application/json"];

/** Query keys, shared with the events client so it can invalidate exactly what changed. */
export const keys = {
  health: () => ["health"] as const,
  system: () => ["system"] as const,
  chain: () => ["chain"] as const,
  /** Everything that the bridge wrote down about rounds. */
  ledger: () => ["chain", "ledger"] as const,
  chainRounds: (run: string | null) => ["chain", "ledger", "rounds", run] as const,
  chainRound: (run: string, round: string) => ["chain", "ledger", "round", run, round] as const,
  chainSlashes: () => ["chain", "ledger", "slashes"] as const,
  /** What the page itself reads from a chain (components/chain/useChainReads.ts). */
  chainReads: () => ["chain-reads"] as const,
  capabilities: () => ["capabilities"] as const,
  readiness: () => ["readiness"] as const,
  systemStatus: () => ["admin", "system"] as const,
  experiments: () => ["experiments"] as const,
  experiment: (exp: string) => ["experiment", exp] as const,
  rounds: (exp: string) => ["experiment", exp, "rounds"] as const,
  round: (exp: string, round: string) => ["experiment", exp, "round", round] as const,
  clients: (exp: string, round: string) => ["experiment", exp, "round", round, "clients"] as const,
  projection: (exp: string, round: string) =>
    ["experiment", exp, "round", round, "projection"] as const,
  evaluation: (exp: string, round: string) =>
    ["experiment", exp, "round", round, "evaluation"] as const,
  attacks: (exp: string) => ["experiment", exp, "attacks"] as const,
  history: (exp: string, client: string) => ["experiment", exp, "history", client] as const,
  /** Every page and filter of a run's audit log. */
  auditLog: (exp: string) => ["experiment", exp, "audit"] as const,
  audit: (exp: string, query: AuditQuery) => ["experiment", exp, "audit", query] as const,
  /** How the run's models were made, whichever round is open. */
  lineages: (exp: string) => ["experiment", exp, "lineage"] as const,
  lineage: (exp: string, round: string) => ["experiment", exp, "lineage", round] as const,
  results: () => ["results"] as const,
  policies: () => ["policies"] as const,
  policy: (version: string) => ["policies", version] as const,
  labJobs: () => ["lab", "jobs"] as const,
  labJob: (id: string) => ["lab", "jobs", id] as const,
  probes: (exp: string) => ["experiment", exp, "probes"] as const,
  studio: () => ["studio"] as const,
  presets: () => ["studio", "presets"] as const,
  /** The lists of scenarios, however long; an open scenario is asked for on its own. */
  scenarioLists: () => ["studio", "scenarios", "list"] as const,
  scenarioList: (rows: ListLength) => ["studio", "scenarios", "list", rows] as const,
  scenario: (id: string) => ["studio", "scenarios", id] as const,
  /** Everything about sessions: what an event touches. */
  sessions: () => ["studio", "sessions"] as const,
  /** The lists of sessions, with or without their rosters. */
  sessionLists: () => ["studio", "sessions", "list"] as const,
  sessionList: (rows: ListLength) => ["studio", "sessions", "list", rows] as const,
  sessionNames: () => ["studio", "sessions", "list", "names"] as const,
  session: (id: string) => ["studio", "sessions", id] as const,
  sessionRounds: (id: string) => ["studio", "sessions", id, "rounds"] as const,
  scoreboard: (id: string) => ["studio", "sessions", id, "scoreboard"] as const,
  timeline: (id: string) => ["studio", "sessions", id, "timeline"] as const,
  comparisonList: (rows: ListLength) => ["studio", "comparisons", "list", rows] as const,
  comparison: (id: string) => ["studio", "comparisons", id] as const,
};

/**
 * While another round of the same run loads, the round on screen stays (Layout marks the page as
 * busy), so stepping through a run or following a live one never flashes loading blocks.
 */
const sameRun =
  (exp: string | null | undefined) =>
  <T>(previous: T | undefined, query: { queryKey: readonly unknown[] } | undefined) =>
    query?.queryKey[1] === exp ? previous : undefined;

const enabledFor = (...ids: (string | null | undefined)[]): boolean =>
  ids.every((id) => typeof id === "string" && id !== "");

/** Asks again for everything on screen that failed, so that one Retry is enough. */
export function useRetryFailed(): () => void {
  const client = useQueryClient();
  return useCallback(() => {
    void client.refetchQueries({ type: "active", predicate: (q) => q.state.status === "error" });
  }, [client]);
}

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

/** The System page follows worker heartbeats, which are written every 5 s (JOB_HEARTBEAT_S). */
export const SYSTEM_PAGE_POLL_MS = 5 * SECOND;

/** How often the top bar re-reads /readyz (API and worker status, I-34). */
export const READINESS_POLL_MS = 15 * SECOND;

/**
 * GET /readyz. "Not ready" (503) still carries the checks (that is the point), so it resolves to
 * the body; an answer without checks and a network failure are errors.
 */
export function useReadiness() {
  return useQuery({
    queryKey: keys.readiness(),
    queryFn: async ({ signal }): Promise<Schemas["Readiness"]> => {
      let result;
      try {
        result = await api.GET("/api/v1/readyz", { signal });
      } catch (cause) {
        throw offlineError(cause);
      }
      if (result.data !== undefined) return result.data;
      const body: unknown = result.error; // a proxy that finds no API says 503 with a page of its own
      if (typeof body === "object" && body !== null && "checks" in body)
        return body as Schemas["Readiness"];
      throw toApiError(result.error, result.response);
    },
    staleTime: STALE.readiness,
    refetchInterval: READINESS_POLL_MS,
    retry: false,
  });
}

/** GET /admin/system: the Admin System page (I-34). */
export function useSystemStatus() {
  return useQuery({
    queryKey: keys.systemStatus(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/admin/system", { signal })),
    staleTime: STALE.systemStatus,
    refetchInterval: pollEvery(SYSTEM_PAGE_POLL_MS),
  });
}

export function useChainStatus() {
  return useQuery({
    queryKey: keys.chain(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/chain/status", { signal })),
    staleTime: STALE.chain,
    // A bridge that is killed tells nobody: its silence is only seen by asking again.
    refetchInterval: (query) =>
      query.state.data?.rules != null ? pollEvery(BRIDGE_POLL_MS)() : false,
  });
}

const BRIDGE_POLL_MS = 10 * SECOND;

/** The most that one answer holds. */
export const LEDGER_ROUNDS = 200;

/**
 * The rounds that the bridge settles, newest first: of one run, or of all. Ask only when a bridge
 * has seen contracts (`rules` of the chain's status); before that there is nothing to tell.
 */
export function useChainRounds(run: string | null, { enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: keys.chainRounds(run),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/chain/rounds", {
          params: { query: { limit: LEDGER_ROUNDS, ...(run === null ? {} : { run_id: run }) } },
          signal,
        }),
      ),
    staleTime: STALE.ledger,
    enabled,
  });
}

/** One round on the chain: its clients, the evidence, the events and the transactions. */
export function useChainRound(run: string | null | undefined, round: string | null | undefined) {
  return useQuery({
    queryKey: keys.chainRound(run ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/chain/rounds/{run_id}/{round_id}", {
          params: { path: { run_id: run ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.ledger,
    enabled: enabledFor(run, round),
    // While another round loads, the one on screen stays.
    placeholderData: (previous) => previous,
  });
}

/** All slashed stake on these contracts. */
export function useChainSlashes({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: keys.chainSlashes(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/chain/slashes", { signal })),
    staleTime: STALE.ledger,
    enabled,
  });
}

/**
 * What this deployment can do (I-27): firewall stages, attacks with parameter schemas, lab limits,
 * worker liveness. The console reads features from here instead of hardcoding them. Re-polled with
 * /system so "no worker running" clears once a worker starts.
 */
export function useCapabilities() {
  return useQuery({
    queryKey: keys.capabilities(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/capabilities", { signal })),
    staleTime: STALE.capabilities,
    refetchInterval: SYSTEM_POLL_MS,
  });
}

export type StageId = Schemas["StageCapability"]["id"];

/** One firewall stage's availability, or undefined while capabilities load (or failed). */
export function useStageCapability(id: StageId): Schemas["StageCapability"] | undefined {
  return useCapabilities().data?.stages.find((s) => s.id === id);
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

export function useRound(
  exp: string | null | undefined,
  round: string | null | undefined,
  { enabled = true }: { enabled?: boolean } = {},
) {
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
    enabled: enabledFor(exp, round) && enabled,
    placeholderData: sameRun(exp),
  });
}

export function useClients(
  exp: string | null | undefined,
  round: string | null | undefined,
  { enabled = true }: { enabled?: boolean } = {},
) {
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
    enabled: enabledFor(exp, round) && enabled,
    placeholderData: sameRun(exp),
  });
}

export function useProjection(
  exp: string | null | undefined,
  round: string | null | undefined,
  { enabled = true }: { enabled?: boolean } = {},
) {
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
    enabled: enabled && enabledFor(exp, round),
    placeholderData: sameRun(exp),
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

/** The attack monitor's data for a whole run (IF-API-21). */
export function useRunAttacks(exp: string | null | undefined) {
  return useQuery({
    queryKey: keys.attacks(exp ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/runs/{run_id}/attacks", {
          params: { path: { run_id: exp ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.attacks,
    enabled: enabledFor(exp),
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

export function useAudit(
  exp: string | null | undefined,
  query: AuditQuery = {},
  {
    enabled = true,
    keep = false,
  }: {
    enabled?: boolean;
    /** The page on screen stays while another page or filter of the same log loads. */
    keep?: boolean;
  } = {},
) {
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
    enabled: enabledFor(exp) && enabled,
    ...(keep ? { placeholderData: sameRun(exp) } : {}),
  });
}

export type AuditExportFormat = NonNullable<
  operations["exportAudit"]["parameters"]["query"]
>["format"];

/** The whole log as a file: the records that match `query`, whatever page is open. */
export function auditExportUrl(
  exp: string,
  query: AuditQuery,
  format: "csv" | "jsonl",
  columns: readonly string[],
): string {
  const params = new URLSearchParams({ format });
  for (const [key, value] of Object.entries(query)) {
    if (key !== "cursor" && key !== "limit") params.set(key, String(value));
  }
  // A line file holds the records as they were written, so it has no columns to choose.
  if (format === "csv") params.set("columns", columns.join(","));
  return `${apiBaseUrl()}/api/v1/experiments/${encodeURIComponent(exp)}/audit/export?${params.toString()}`;
}

/** How the round's model was made: the open-source model, the nodes, and what was merged. */
const UNDER_WAY_POLL_MS = 2 * SECOND;

export function useLineage(exp: string | null | undefined, round: string | null | undefined) {
  return useQuery({
    queryKey: keys.lineage(exp ?? "", round ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}/lineage", {
          params: { path: { experiment_id: exp ?? "", round_id: round ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.lineage,
    // The nodes of a round under way appear one by one; a finished round is told by the events.
    refetchInterval: (query) =>
      query.state.data?.under_way === true ? pollEvery(UNDER_WAY_POLL_MS)() : false,
    enabled: enabledFor(exp, round),
    placeholderData: sameRun(exp),
  });
}

export function useResults() {
  return useQuery({
    queryKey: keys.results(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/results", { signal })),
    staleTime: STALE.results,
  });
}

export function usePolicies({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: keys.policies(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/policies", { signal })),
    staleTime: STALE.policies,
    enabled,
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
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.labJobs() });
    },
  });
}

export function useCancelLabJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/lab/jobs/{job_id}", { params: { path: { job_id: id } } })),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.labJobs() });
    },
  });
}

/** Re-queue an interrupted job (202). 409 when it is not interrupted or another run holds the lab. */
export function useRetryLabJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.POST("/api/v1/lab/jobs/{job_id}/retry", { params: { path: { job_id: id } } })),
    // keys.labJobs() is a prefix of every keys.labJob(id): one call refreshes the list and the job.
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.labJobs() });
    },
  });
}

// ---------------------------------------------------------------- behaviour probe (P1-10)

/** While a probe is queued or running its list is polled (probe events stay internal). */
export const PROBE_POLL_MS = SECOND;

export function useProbes(exp: string | null | undefined) {
  return useQuery({
    queryKey: keys.probes(exp ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/experiments/{experiment_id}/probes", {
          params: { path: { experiment_id: exp ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.probe,
    enabled: enabledFor(exp),
    retry: (count, error) => error.status !== 403 && count < 2,
    refetchInterval: (query) =>
      query.state.data?.items.some((p) => p.status === "queued" || p.status === "running") === true
        ? pollEvery(PROBE_POLL_MS)()
        : false,
  });
}

/** Queue a probe of the run's last global adapter (202; 409 when one is in progress). */
export function useCreateProbe(exp: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/experiments/{experiment_id}/probes", {
          params: { path: { experiment_id: exp } },
          body: { round: "final" },
        }),
      ),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.probes(exp) });
    },
  });
}

// ---------------------------------------------------------------- Studio (I-29, I-30)

export type RosterNode = Schemas["RosterNode"];
export type NodeBulk =
  operations["bulkAddScenarioNodes"]["requestBody"]["content"]["application/json"];
export type NodePatch = Schemas["NodePatch"];
export type ScenarioIn = Schemas["ScenarioIn"];
export type ScenarioPatch = Schemas["ScenarioPatch"];

/** The Studio routes' prefix, for "Source:" captions. */
export const STUDIO_API = "/api/v1/studio";

export function useStudioPresets() {
  return useQuery({
    queryKey: keys.presets(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/presets", { signal })),
    staleTime: STALE.studio,
  });
}

/** So many of the newest entries of a list, or every one. */
export type ListLength = number | "all";
/** The length a list begins with, and what "show more" adds. */
export const LIST_STEP = 50;
/** The longest list the API gives by number; beyond it there is only "all". */
export const LIST_MOST = 1000;
const newest = (rows: ListLength) => ({ query: rows === "all" ? {} : { limit: rows } });

export function useScenarios(rows: ListLength = LIST_STEP) {
  return useQuery({
    queryKey: keys.scenarioList(rows),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/scenarios", { params: newest(rows), signal })),
    staleTime: STALE.studio,
    placeholderData: keepPreviousData, // the rows on screen stay while more are fetched
  });
}

export function useScenario(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.scenario(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/scenarios/{scenario_id}", {
          params: { path: { scenario_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.studio,
    enabled: enabledFor(id),
  });
}

/** After a scenario write: store the returned scenario and refresh the list. */
function useScenarioWrite<V>(fn: (vars: V) => Promise<Schemas["Scenario"]>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (sc) => {
      client.setQueryData(keys.scenario(sc.id), sc);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.scenarioLists() });
    },
  });
}

/** Omitted fields take the API's defaults (ScenarioIn), so the console does not repeat them. */
export function useCreateScenario() {
  return useScenarioWrite((body: Pick<ScenarioIn, "name"> & Partial<ScenarioIn>) =>
    unwrap(api.POST("/api/v1/studio/scenarios", { body: body as ScenarioIn })),
  );
}

export function usePatchScenario(id: string) {
  const client = useQueryClient();
  return useScenarioWrite(async (body: ScenarioPatch) => {
    try {
      return await unwrap(
        api.PATCH("/api/v1/studio/scenarios/{scenario_id}", {
          params: { path: { scenario_id: id } },
          body,
        }),
      );
    } catch (err) {
      // Refused because somebody else saved: the page shows their scenario beside the message.
      if (err instanceof ApiError && err.slug === "scenario-changed")
        await client.refetchQueries({ queryKey: keys.scenario(id), exact: true });
      throw err;
    }
  });
}

export function useDuplicateScenario() {
  return useScenarioWrite((id: string) =>
    unwrap(
      api.POST("/api/v1/studio/scenarios/{scenario_id}/duplicate", {
        params: { path: { scenario_id: id } },
      }),
    ),
  );
}

export function useInstantiatePreset() {
  return useScenarioWrite(
    ({ preset, seed, mode }: { preset: string; seed?: number; mode?: "real" | "synthetic" }) =>
      unwrap(
        api.POST("/api/v1/studio/presets/{preset_id}/instantiate", {
          params: { path: { preset_id: preset } },
          body: {
            ...(seed === undefined ? {} : { seed }),
            ...(mode === undefined ? {} : { mode }),
          },
        }),
      ),
  );
}

export function useDeleteScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/v1/studio/scenarios/{scenario_id}", {
        params: { path: { scenario_id: id } },
      });
      if (!response.ok) throw toApiError(error, response);
      return id;
    },
    onSuccess: (id) => {
      client.removeQueries({ queryKey: keys.scenario(id) });
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.scenarioLists() });
    },
  });
}

export function useAddNode(scenarioId: string) {
  return useScenarioWrite((body: RosterNode) =>
    unwrap(
      api.POST("/api/v1/studio/scenarios/{scenario_id}/nodes", {
        params: { path: { scenario_id: scenarioId } },
        body,
      }),
    ),
  );
}

export function useBulkNodes(scenarioId: string) {
  return useScenarioWrite((body: NodeBulk) =>
    unwrap(
      api.POST("/api/v1/studio/scenarios/{scenario_id}/nodes/bulk", {
        params: { path: { scenario_id: scenarioId } },
        body,
      }),
    ),
  );
}

export function usePatchNode(scenarioId: string) {
  return useScenarioWrite(({ nodeId, body }: { nodeId: string; body: NodePatch }) =>
    unwrap(
      api.PATCH("/api/v1/studio/scenarios/{scenario_id}/nodes/{node_id}", {
        params: { path: { scenario_id: scenarioId, node_id: nodeId } },
        body,
      }),
    ),
  );
}

export function useDeleteNode(scenarioId: string) {
  return useScenarioWrite((nodeId: string) =>
    unwrap(
      api.DELETE("/api/v1/studio/scenarios/{scenario_id}/nodes/{node_id}", {
        params: { path: { scenario_id: scenarioId, node_id: nodeId } },
      }),
    ),
  );
}

export function useStudioSessions(rows: ListLength = LIST_STEP) {
  return useQuery({
    queryKey: keys.sessionList(rows),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/sessions", { params: newest(rows), signal })),
    staleTime: STALE.session,
    placeholderData: keepPreviousData,
  });
}

/** The name and state of every session, without the rosters. */
export function useSessionNames(enabled = true) {
  return useQuery({
    queryKey: keys.sessionNames(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/session-names", { signal })),
    staleTime: STALE.session,
    enabled,
  });
}

const ACTIVE_SESSION = new Set(["queued", "running", "pausing", "stopping"]);

/** A session; polled every 2 s while rounds are queued or running (events also invalidate it). */
export function useStudioSession(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.session(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/sessions/{session_id}", {
          params: { path: { session_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.session,
    enabled: enabledFor(id),
    refetchInterval: (q) =>
      q.state.data !== undefined && ACTIVE_SESSION.has(q.state.data.status)
        ? pollEvery(STALE.session)()
        : false,
  });
}

export function useStartSession() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (scenarioId: string) =>
      unwrap(api.POST("/api/v1/studio/sessions", { body: { scenario_id: scenarioId } })),
    onSuccess: (ss) => {
      client.setQueryData(keys.session(ss.id), ss);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.sessionLists() });
    },
  });
}

export type SessionControl = "step" | "run" | "resume" | "pause" | "stop";

/** Step, run n, resume, pause or stop a session; the response is the session's new state. */
export function useSessionControl(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ action, rounds }: { action: SessionControl; rounds?: number }) => {
      const path = { params: { path: { session_id: id } } };
      switch (action) {
        case "step":
          return unwrap(api.POST("/api/v1/studio/sessions/{session_id}/step", path));
        case "run":
          return unwrap(
            api.POST("/api/v1/studio/sessions/{session_id}/run", {
              ...path,
              body: { rounds: rounds ?? 1 },
            }),
          );
        case "resume":
          return unwrap(api.POST("/api/v1/studio/sessions/{session_id}/resume", path));
        case "pause":
          return unwrap(api.POST("/api/v1/studio/sessions/{session_id}/pause", path));
        case "stop":
          return unwrap(api.POST("/api/v1/studio/sessions/{session_id}/stop", path));
      }
    },
    onSuccess: (ss) => {
      client.setQueryData(keys.session(ss.id), ss);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.sessionLists() });
    },
  });
}

function useSessionWrite<V>(id: string, fn: (vars: V) => Promise<Schemas["Session"]>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (ss) => {
      client.setQueryData(keys.session(ss.id), ss);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.timeline(id) });
    },
  });
}

export function useAddSessionNode(id: string) {
  return useSessionWrite(id, (body: RosterNode) =>
    unwrap(
      api.POST("/api/v1/studio/sessions/{session_id}/nodes", {
        params: { path: { session_id: id } },
        body,
      }),
    ),
  );
}

export function useBulkSessionNodes(id: string) {
  return useSessionWrite(id, (body: NodeBulk) =>
    unwrap(
      api.POST("/api/v1/studio/sessions/{session_id}/nodes/bulk", {
        params: { path: { session_id: id } },
        body,
      }),
    ),
  );
}

export function usePatchSessionNode(id: string) {
  return useSessionWrite(id, ({ nodeId, body }: { nodeId: string; body: NodePatch }) =>
    unwrap(
      api.PATCH("/api/v1/studio/sessions/{session_id}/nodes/{node_id}", {
        params: { path: { session_id: id, node_id: nodeId } },
        body,
      }),
    ),
  );
}

export function useDeleteSessionNode(id: string) {
  return useSessionWrite(id, (nodeId: string) =>
    unwrap(
      api.DELETE("/api/v1/studio/sessions/{session_id}/nodes/{node_id}", {
        params: { path: { session_id: id, node_id: nodeId } },
      }),
    ),
  );
}

export function useSessionRounds(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.sessionRounds(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/sessions/{session_id}/rounds", {
          params: { path: { session_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.session,
    enabled: enabledFor(id),
  });
}

export function useScoreboard(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.scoreboard(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/sessions/{session_id}/scoreboard", {
          params: { path: { session_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.session,
    enabled: enabledFor(id),
  });
}

export function useTimeline(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.timeline(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/sessions/{session_id}/timeline", {
          params: { path: { session_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.session,
    enabled: enabledFor(id),
  });
}

// ---- I-32: scenario files and aggregator comparisons

export type ScenarioImportResult = Schemas["ScenarioImportResult"];

/** A new scenario from a file; `dry_run` only reports what the file holds. */
export function useImportScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { yaml: string; dry_run: boolean }) =>
      unwrap(api.POST("/api/v1/studio/scenarios/import", { body })),
    onSuccess: (res) => {
      if (res.scenario) client.setQueryData(keys.scenario(res.scenario.id), res.scenario);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.scenarioLists() });
    },
  });
}

/** Replace a scenario with a file's contents; `dry_run` returns the diff and changes nothing. */
export function useReimportScenario(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { yaml: string; dry_run: boolean }) =>
      unwrap(
        api.POST("/api/v1/studio/scenarios/{scenario_id}/import", {
          params: { path: { scenario_id: id } },
          body,
        }),
      ),
    onSuccess: (res) => {
      if (res.scenario) client.setQueryData(keys.scenario(id), res.scenario);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.scenarioLists() });
    },
  });
}

export function scenarioExportUrl(id: string): string {
  return `${apiBaseUrl()}/api/v1/studio/scenarios/${id}/export`;
}

export function useCreateComparison() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { scenario_id: string; arms?: string[] }) =>
      unwrap(api.POST("/api/v1/studio/comparisons", { body })),
    onSuccess: (c) => {
      client.setQueryData(keys.comparison(c.id), c);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.studio() });
    },
  });
}

export function useComparisons(rows: ListLength = LIST_STEP) {
  return useQuery({
    queryKey: keys.comparisonList(rows),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/comparisons", { params: newest(rows), signal })),
    staleTime: STALE.studio,
    placeholderData: keepPreviousData,
  });
}

export function useComparison(id: string | null | undefined) {
  return useQuery({
    queryKey: keys.comparison(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/comparisons/{comparison_id}", {
          params: { path: { comparison_id: id ?? "" } },
          signal,
        }),
      ),
    staleTime: STALE.session,
    enabled: enabledFor(id),
    refetchInterval: (q) =>
      q.state.data?.status === "running" ? pollEvery(STALE.session)() : false,
  });
}

export function useStopComparison(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/studio/comparisons/{comparison_id}/stop", {
          params: { path: { comparison_id: id } },
        }),
      ),
    onSuccess: (c) => {
      client.setQueryData(keys.comparison(id), c);
    },
  });
}
