import { http, HttpResponse } from "msw/http";

import { apiBaseUrl } from "../../api/client";
import { fixture, fixtures, type Fixture } from "../fixtures";

function sameQuery(url: URL, query: Record<string, string>): boolean {
  const actual = [...url.searchParams.entries()].sort();
  const expected = Object.entries(query).sort();
  return JSON.stringify(actual) === JSON.stringify(expected);
}

const METHOD = { GET: http.get, POST: http.post, DELETE: http.delete } as const;

function handlerFor(fx: Fixture) {
  return METHOD[fx.request.method](apiBaseUrl() + fx.request.path, ({ request }) => {
    if (!sameQuery(new URL(request.url), fx.request.query)) return undefined;
    return HttpResponse.json(fx.body as never, { status: fx.status, headers: fx.headers });
  });
}

/**
 * Fixtures that answer the same request differently (the lab when disabled, a second POST) are not
 * served by default: a test opts in with `server.use(fixtureHandler("lab-jobs-disabled"))`.
 */
const OPT_IN = new Set([
  "lab-jobs-disabled",
  "lab-create-conflict",
  "lab-create-short",
  "chain-status-anvil",
  "chain-status-simulated",
]);

/**
 * One handler per recorded fixture: same method, path and query get the recorded status, headers
 * and body back. Anything else is unhandled, and setup.ts makes unhandled requests fail the test.
 */
export const handlers = Object.values(fixtures)
  .filter((fx) => !OPT_IN.has(fx.name) && fx.status !== 101)
  .map(handlerFor);

export function fixtureHandler(name: string) {
  return handlerFor(fixture(name));
}
