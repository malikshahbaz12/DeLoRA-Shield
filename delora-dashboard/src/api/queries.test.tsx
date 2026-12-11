import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { testQueryClient } from "../test/render";
import { STALE, useClients, useLabJobs, useRound, useRounds, useSystem } from "./queries";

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
});
