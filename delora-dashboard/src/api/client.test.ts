import { describe, expect, it, vi } from "vitest";

import { fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { api, apiAddress, ApiError, offlineError, toApiError, unwrap } from "./client";

describe("unwrap", () => {
  it("returns the recorded body for a 200", async () => {
    const data = await unwrap(api.GET("/api/v1/system"));
    expect(data).toEqual(fixture("system").body);
  });

  it("parses a recorded problem+json 404 into an ApiError with the request id", async () => {
    const recorded = fixture("round-missing");
    const problem = recorded.body as {
      type: string;
      title: string;
      detail: string;
      request_id: string;
    };
    const error = await unwrap(
      api.GET("/api/v1/experiments/{experiment_id}/rounds/{round_id}", {
        params: {
          path: { experiment_id: "e2_detection--backdoor-r0_4-a0_5-s0", round_id: "round-999" },
        },
      }),
    ).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(recorded.status);
    expect(apiError.type).toBe(problem.type);
    expect(apiError.title).toBe("Not found");
    expect(apiError.detail).toBe(problem.detail);
    expect(apiError.requestId).toBe(problem.request_id);
    expect(apiError.slug).toBe(problem.type.replace("urn:delora-shield:problem:", ""));
    expect(apiError.offline).toBe(false);
  });

  it.each([
    [413, "Content Too Large", "Too large"],
    [422, "Unprocessable Entity", "Not accepted"],
    [409, "Conflict", "Not possible"],
    [418, "I'm a Teapot", "I'm a Teapot"],
  ])("says what a %i means, not the standard's name for it", (status, title, words) => {
    const error = toApiError({ title, detail: "why" }, new Response(null, { status }));
    expect(error.title).toBe(words);
    expect(error.detail).toBe("why");
  });

  it("names the address that the browser asks, also where the API is behind the console", () => {
    expect(offlineError(null).detail).toContain(`No response from ${apiAddress()}.`);
    vi.stubEnv("VITE_API_URL", "/");
    expect(apiAddress()).toBe(window.location.origin);
    vi.unstubAllEnvs();
  });

  it("parses the recorded 403 lab-disabled problem", async () => {
    server.use(fixtureHandler("lab-jobs-disabled"));
    const error = (await unwrap(api.GET("/api/v1/lab/jobs")).catch((e: unknown) => e)) as ApiError;
    expect(error.status).toBe(fixture("lab-jobs-disabled").status);
    expect(error.detail).toContain("DELORA_LAB_ENABLED=1");
  });

  it("turns a network failure into an offline ApiError", async () => {
    const error = (await unwrap(Promise.reject(new TypeError("fetch failed"))).catch(
      (e: unknown) => e,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.offline).toBe(true);
    expect(error.requestId).toBeNull();
    expect(error.detail).toContain("make api");
  });

  it("never reaches a live API: an unrecorded request fails instead", async () => {
    const error = (await unwrap(
      api.GET("/api/v1/experiments/{experiment_id}/rounds", {
        params: { path: { experiment_id: "not-recorded" } },
      }),
    ).catch((e: unknown) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.offline).toBe(true);
  });
});
