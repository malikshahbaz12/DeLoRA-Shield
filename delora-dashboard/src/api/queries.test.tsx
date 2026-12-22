import { renderHook, waitFor } from "@testing-library/react";
import { http, type HttpResponse } from "msw/http";
import type { ReactNode } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "./client";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { testQueryClient } from "../test/render";
import {
  STALE,
  useCapabilities,
  useClients,
  useLabJobs,
  useRetryLabJob,
  useRound,
  useRounds,
  useStageCapability,
  useSystem,
} from "./queries";

const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";

function wrapper() {
  const client = testQueryClient();
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, Wrapper };
}

describe("query hooks", () => {
  it("documents the stale times required by I-16", () => {
    expect(STALE.system).toBe(30_000);
    expect(STALE.rounds).toBe(10_000);
    expect(STALE.clients).toBe(10_000);
    expect(STALE.results).toBe(300_000);
    expect(STALE.policies).toBe(300_000);
  });

  it("useSystem returns the recorded /system response", async () => {
    const { Wrapper } = wrapper();
    const { result } = renderHook(() => useSystem(), { wrapper: Wrapper });
    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(fixture("system").body);
  });

  it("round hooks return the recorded round, rounds and clients", async () => {
    const round = (body("round") as { round_id: string }).round_id;
    const { Wrapper } = wrapper();
    const { result } = renderHook(
      () => ({
        rounds: useRounds(EXP),
        round: useRound(EXP, round),
        clients: useClients(EXP, round),
      }),
      { wrapper: Wrapper },
    );
    await waitFor(() => {
      expect(result.current.clients.isSuccess && result.current.round.isSuccess).toBe(true);
    });
    expect(result.current.rounds.data).toEqual(fixture("rounds").body);
    expect(result.current.round.data).toEqual(fixture("round").body);
    expect(result.current.clients.data).toEqual(fixture("clients").body);
  });

  it("keeps the round on screen while the next one of the same run loads", async () => {
    const round = (body("round") as { round_id: string }).round_id;
    server.use(
      http.get(
        `${apiBaseUrl()}/api/v1/experiments/:exp/rounds/next`,
        () => new Promise<HttpResponse<null>>(() => undefined), // never answers
      ),
    );
    const { Wrapper } = wrapper();
    const { result, rerender } = renderHook(({ exp, id }) => useRound(exp, id), {
      wrapper: Wrapper,
      initialProps: { exp: EXP, id: round },
    });
    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    rerender({ exp: EXP, id: "next" });
    expect(result.current.isPlaceholderData).toBe(true);
    expect(result.current.data).toEqual(fixture("round").body);
    // Another run never borrows this run's numbers, not even for a moment.
    rerender({ exp: "another-run", id: "next" });
    expect(result.current.data).toBeUndefined();
    expect(result.current.isPending).toBe(true);
  });

  it("does not fetch until both ids are known", () => {
    const { Wrapper } = wrapper();
    const { result } = renderHook(() => useRound(EXP, null), { wrapper: Wrapper });
    expect(result.current.fetchStatus).toBe("idle");
  });

  it("exposes a 403 from the lab as a typed ApiError without retrying", async () => {
    server.use(fixtureHandler("lab-jobs-disabled"));
    const { Wrapper } = wrapper();
    const { result } = renderHook(() => useLabJobs(), { wrapper: Wrapper });
    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect(result.current.error?.status).toBe(403);
    expect(result.current.failureCount).toBe(1);
  });

  it("useCapabilities returns the recorded /capabilities response", async () => {
    const { Wrapper } = wrapper();
    const { result } = renderHook(() => useCapabilities(), { wrapper: Wrapper });
    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(fixture("capabilities").body);
    expect(STALE.capabilities).toBe(10_000);
  });

  it("useStageCapability picks one stage, undefined until capabilities arrive", async () => {
    const { Wrapper } = wrapper();
    const { result } = renderHook(() => useStageCapability("stage2"), { wrapper: Wrapper });
    expect(result.current).toBeUndefined();
    const recorded = (body("capabilities") as Schemas["Capabilities"]).stages.find(
      (st) => st.id === "stage2",
    );
    await waitFor(() => {
      expect(result.current).toEqual(recorded);
    });
  });

  it("useRetryLabJob posts the retry and returns the re-queued job", async () => {
    const { Wrapper } = wrapper();
    const job = fixture("lab-retry");
    const id = (job.body as Schemas["LabJob"]).id;
    const { result } = renderHook(() => useRetryLabJob(), { wrapper: Wrapper });
    result.current.mutate(id);
    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(job.body);
  });

  it("useRetryLabJob exposes the 409 when the job is not interrupted", async () => {
    server.use(fixtureHandler("lab-retry-conflict"));
    const { Wrapper } = wrapper();
    const id = (body("lab-retry") as Schemas["LabJob"]).id;
    const { result } = renderHook(() => useRetryLabJob(), { wrapper: Wrapper });
    result.current.mutate(id);
    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect(result.current.error?.status).toBe(409);
  });
});
