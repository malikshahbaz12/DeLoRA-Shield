import { http, HttpResponse } from "msw/http";

import { apiBaseUrl } from "../../api/client";
import { fixture, fixtures, type Fixture } from "../fixtures";

function sameQuery(url: URL, query: Record<string, string>): boolean {
  const actual = [...url.searchParams.entries()].sort();
  const expected = Object.entries(query).sort();
  return JSON.stringify(actual) === JSON.stringify(expected);
}

const METHOD = {
  GET: http.get,
  POST: http.post,
  PUT: http.put,
  PATCH: http.patch,
  DELETE: http.delete,
} as const;

function handlerFor(fx: Fixture) {
  return METHOD[fx.request.method](apiBaseUrl() + fx.request.path, ({ request }) => {
    if (!sameQuery(new URL(request.url), fx.request.query)) return undefined;
    // Files (a YAML scenario) were recorded as text, with their own content type.
    if (typeof fx.body === "string") {
      return new HttpResponse(fx.body, { status: fx.status, headers: fx.headers });
    }
    return HttpResponse.json(fx.body as never, { status: fx.status, headers: fx.headers });
  });
}

/**
 * Fixtures that answer the same request differently (the lab when disabled, a second POST) are not
 * served by default: a test opts in with `server.use(fixtureHandler("lab-jobs-disabled"))`.
 */
const OPT_IN = new Set([
  // I-34: readiness with no worker online (503)
  "readyz-no-worker",
  // I-33: server-mode answers (the default auth-me is local mode)
  "auth-me-signed-out",
  "auth-me-admin",
  "auth-me-viewer",
  "auth-me-analyst",
  "auth-me-operator",
  "experiments-unauthenticated",
  // T3.9: a day of work in server mode (a second answer to the activity log and the user list)
  "admin-user-actions-day",
  "admin-users-day",
  // P1-09: the run list with an imported run (a second answer to GET /experiments)
  "experiments-imported",
  // P1-10: the run list with a probe-able run; the probe list before a probe; a second POST
  "experiments-probe",
  "probes-empty",
  "probe-create-busy",
  "studio-create-forbidden",
  // I-32: three answers to POST /studio/scenarios/import (tests choose by the request body)
  "studio-import",
  "studio-import-dry",
  "studio-import-invalid",
  "lab-jobs-disabled",
  "lab-create-conflict",
  "lab-create-short",
  "chain-status-anvil",
  "chain-status-simulated",
  // P5-09: contracts that a bridge has seen, and the run list with the three runs settled on them
  "chain-status-ledger",
  "experiments-ledger",
  // ADR-023: live nodes switched on, with one run whose round is open and one that is over
  "live-runs-two",
  "capabilities-no-worker",
  "lab-retry-conflict",
  // Studio: the same request answered at another moment, or a second answer to one route.
  "studio-scenarios-disabled",
  "studio-instantiate-unavailable",
  "studio-scenario-empty",
  "studio-scenario-changed",
  "studio-bulk-honest",
  "studio-node-invalid",
  "studio-session-ready",
  "studio-session-r1",
  "studio-session-r3",
  "studio-rounds-r1",
  "studio-scoreboard-r1",
  "studio-timeline-r1",
  "studio-session-step-ended",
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
