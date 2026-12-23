/** Studio data for the browser tests, made through the API: small fast previews on one roster. */
import { expect, type APIRequestContext } from "@playwright/test";

import { API_URL } from "./helpers.js";

const STUDIO = `${API_URL}/api/v1/studio`;

export async function studioEnabled(request: APIRequestContext): Promise<boolean> {
  return (await request.get(`${STUDIO}/scenarios`)).status() !== 403;
}

async function post<T>(request: APIRequestContext, path: string, data: object = {}): Promise<T> {
  const res = await request.post(`${STUDIO}${path}`, { data });
  expect(res.ok(), `POST ${path}: ${await res.text()}`).toBe(true);
  return (await res.json()) as T;
}

/** A network of 20 nodes with a ring of 8, as a fast preview of `rounds` rounds. */
export async function makeScenario(
  request: APIRequestContext,
  name: string,
  rounds: number,
): Promise<string> {
  const { id } = await post<{ id: string }>(request, "/presets/sybil-40/instantiate", {
    name,
    mode: "synthetic",
  });
  const res = await request.patch(`${STUDIO}/scenarios/${id}`, { data: { rounds } });
  expect(res.ok(), await res.text()).toBe(true);
  return id;
}

/** A session of that scenario with every round run. */
export async function finishedSession(
  request: APIRequestContext,
  name: string,
  rounds: number,
): Promise<{ id: string; exp: string }> {
  const scenario = await makeScenario(request, name, rounds);
  const { id } = await post<{ id: string }>(request, "/sessions", { scenario_id: scenario });
  await post(request, `/sessions/${id}/run`, { rounds });
  let exp = "";
  await expect
    .poll(
      async () => {
        const s = (await (await request.get(`${STUDIO}/sessions/${id}`)).json()) as {
          status: string;
          experiment_id: string | null;
        };
        exp = s.experiment_id ?? "";
        return s.status;
      },
      { timeout: 90_000 },
    )
    .toBe("finished");
  return { id, exp };
}

export async function makeComparison(
  request: APIRequestContext,
  scenario: string,
): Promise<string> {
  return (await post<{ id: string }>(request, "/comparisons", { scenario_id: scenario })).id;
}
