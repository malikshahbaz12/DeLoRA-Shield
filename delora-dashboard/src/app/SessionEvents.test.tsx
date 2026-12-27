/** When the console opens its live connection: only for someone who may read events. */
import { waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { apiBaseUrl } from "../api/client";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderWithClient, testQueryClient } from "../test/render";
import { FakeWebSocket, stubWebSocket } from "../test/socket";
import { SessionEvents } from "./SessionEvents";

const admin = body("auth-me-admin") as Record<string, unknown>;

beforeEach(stubWebSocket);
afterEach(() => {
  vi.unstubAllGlobals();
});

it.each([
  ["nobody is signed in", { ...admin, user: null }],
  ["the second factor is not set up", { ...admin, second_factor_required: true }],
])("stays closed while %s, and opens afterwards", async (_, before) => {
  let me: Record<string, unknown> = before;
  server.use(http.get(apiBaseUrl() + "/api/v1/auth/me", () => HttpResponse.json(me)));
  const client = testQueryClient();
  renderWithClient(<SessionEvents>page</SessionEvents>, client);
  await waitFor(() => {
    expect(client.getQueryData(["me"])).toEqual(before);
  });
  expect(FakeWebSocket.all).toHaveLength(0);

  me = { ...admin, second_factor_required: false };
  await client.invalidateQueries({ queryKey: ["me"] });
  await waitFor(() => {
    expect(FakeWebSocket.all).toHaveLength(1);
  });
});
