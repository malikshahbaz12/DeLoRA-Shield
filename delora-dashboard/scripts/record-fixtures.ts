/**
 * Record real API responses into src/test/fixtures/ (I-16, ADR-008).
 *
 * Usage (with the API running, e.g. `make api`):
 *   npm run record-fixtures -- [--api http://127.0.0.1:8000] [--exp <experiment id>] [--round <round id>]
 *
 * Every fixture is a response the API actually returned: status, the headers the UI reads, and the
 * body, unchanged. MSW (src/test/msw/handlers.ts) serves them back by method, path and query, so
 * unit tests never contain invented numbers. Error responses (e.g. 403 lab-disabled) are recorded
 * too, because the UI must render them.
 */
import { mkdir, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const DEFAULT_EXPERIMENT = "e2_detection--backdoor-r0_4-a0_5-s0";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../src/test/fixtures");

const { values } = parseArgs({
  options: {
    api: { type: "string", default: process.env.VITE_API_URL ?? "http://127.0.0.1:8000" },
    exp: { type: "string", default: DEFAULT_EXPERIMENT },
    round: { type: "string" },
    /** Also record Detection Lab writes (POST/DELETE): runs real synthetic lab jobs. */
    lab: { type: "boolean", default: false },
    /** A second API started without DELORA_LAB_ENABLED, to record the 403 lab-disabled answer. */
    "api-no-lab": { type: "string" },
    /** APIs configured for a local Anvil chain and for a simulated chain (chain-status variants). */
    "api-chain": { type: "string" },
    "api-chain-simulated": { type: "string" },
  },
});
const apiBase = values.api.replace(/\/+$/, "");

export interface Fixture {
  name: string;
  request: {
    method: "GET" | "POST" | "DELETE";
    path: string;
    query: Record<string, string>;
    body?: unknown;
  };
  status: number;
  headers: Record<string, string>;
  body: unknown;
}

const KEPT_HEADERS = ["content-type", "x-request-id"];

async function record(
  name: string,
  apiPath: string,
  query: Record<string, string> = {},
  init: { method?: "GET" | "POST" | "DELETE"; body?: unknown; base?: string } = {},
) {
  const method = init.method ?? "GET";
  const url = new URL((init.base ?? apiBase) + apiPath);
  for (const [k, v] of Object.entries(query)) url.searchParams.set(k, v);
  const response = await fetch(url, {
    method,
    ...(init.body === undefined
      ? {}
      : { body: JSON.stringify(init.body), headers: { "content-type": "application/json" } }),
  });
  const text = await response.text();
  const headers: Record<string, string> = {};
  for (const key of KEPT_HEADERS) {
    const value = response.headers.get(key);
    if (value !== null) headers[key] = value;
  }
  const fixture: Fixture = {
    name,
    request: {
      method,
      path: apiPath,
      query,
      ...(init.body === undefined ? {} : { body: init.body }),
    },
    status: response.status,
    headers,
    body: text === "" ? null : (JSON.parse(text) as unknown),
  };
  await writeFile(path.join(outDir, `${name}.json`), JSON.stringify(fixture, null, 2) + "\n");
  console.log(`${String(response.status).padEnd(4)} ${name}  ${apiPath}`);
  return fixture;
}

function field(body: unknown, key: string): unknown {
  if (typeof body !== "object" || body === null || !(key in body)) {
    throw new Error(`response has no "${key}"`);
  }
  return (body as Record<string, unknown>)[key];
}

async function main() {
  await mkdir(outDir, { recursive: true });
  for (const file of await readdir(outDir)) {
    if (file.endsWith(".json")) await rm(path.join(outDir, file));
  }

  const exp = values.exp;
  const e = encodeURIComponent(exp);

  await record("health", "/api/v1/health");
  await record("system", "/api/v1/system");
  await record("chain-status", "/api/v1/chain/status");
  await record("experiments", "/api/v1/experiments");
  await record("results", "/api/v1/results");
  const policies = await record("policies", "/api/v1/policies");
  for (const item of field(policies.body, "items") as { version: string }[]) {
    await record(`policy-${item.version}`, `/api/v1/policies/${encodeURIComponent(item.version)}`);
  }
  if (!values.lab) await record("lab-jobs", "/api/v1/lab/jobs");

  const rounds = await record("rounds", `/api/v1/experiments/${e}/rounds`);
  if (rounds.status !== 200) throw new Error(`experiment ${exp} not found on ${apiBase}`);
  const roundItems = field(rounds.body, "items") as { round_id: string }[];
  const roundId = values.round ?? roundItems[0]?.round_id;
  if (roundId === undefined) throw new Error(`experiment ${exp} has no rounds`);
  const r = encodeURIComponent(roundId);

  await record("round", `/api/v1/experiments/${e}/rounds/${r}`);
  const clients = await record("clients", `/api/v1/experiments/${e}/rounds/${r}/clients`);
  await record("projection", `/api/v1/experiments/${e}/rounds/${r}/projection`);
  await record("evaluation", `/api/v1/experiments/${e}/rounds/${r}/evaluation`);
  const audit = await record("audit", `/api/v1/experiments/${e}/audit`);
  const next = field(audit.body, "next_cursor");
  if (typeof next === "number") {
    await record("audit-page2", `/api/v1/experiments/${e}/audit`, { cursor: String(next) });
  }
  await record("audit-quarantine", `/api/v1/experiments/${e}/audit`, { verdict: "QUARANTINE" });
  const firstClient = (field(clients.body, "items") as { client_id: string }[])[0]?.client_id;
  if (firstClient !== undefined) {
    await record(
      "history",
      `/api/v1/experiments/${e}/clients/${encodeURIComponent(firstClient)}/history`,
    );
    await record("audit-client", `/api/v1/experiments/${e}/audit`, {
      client_id: firstClient,
      round: roundId,
    });
  }
  await record("round-missing", `/api/v1/experiments/${e}/rounds/round-999`);

  if (values["api-no-lab"] !== undefined) {
    await record("lab-jobs-disabled", "/api/v1/lab/jobs", {}, { base: values["api-no-lab"] });
  }
  if (values["api-chain"] !== undefined) {
    await record("chain-status-anvil", "/api/v1/chain/status", {}, { base: values["api-chain"] });
  }
  if (values["api-chain-simulated"] !== undefined) {
    await record(
      "chain-status-simulated",
      "/api/v1/chain/status",
      {},
      { base: values["api-chain-simulated"] },
    );
  }
  if (values.lab) await recordLab();

  const meta = {
    recorded_at_utc: new Date().toISOString(),
    api: apiBase,
    experiment: exp,
    round: roundId,
    note: "Real responses from delora-api, recorded by scripts/record-fixtures.ts. Do not edit by hand.",
  };
  await writeFile(path.join(outDir, "_meta.json"), JSON.stringify(meta, null, 2) + "\n");
}

const LAB_JOBS = "/api/v1/lab/jobs";

/** Collect live events from the API's WebSocket while `during` runs. */
async function recordEvents(
  name: string,
  query: string,
  during: () => Promise<void>,
  settleMs = 1500,
) {
  const url = `${apiBase.replace(/^http/, "ws")}/api/v1/ws/events${query}`;
  const events: unknown[] = [];
  const socket = new WebSocket(url);
  await new Promise<void>((resolve, reject) => {
    socket.onopen = () => {
      resolve();
    };
    socket.onerror = () => {
      reject(new Error(`cannot connect to ${url}`));
    };
  });
  socket.onmessage = (m: MessageEvent) => {
    events.push(JSON.parse(String(m.data)) as unknown);
  };
  await during();
  await new Promise((resolve) => setTimeout(resolve, settleMs));
  socket.close();
  const fixture = {
    name,
    request: {
      method: "GET",
      path: "/api/v1/ws/events",
      query: query === "" ? {} : Object.fromEntries(new URLSearchParams(query.slice(1))),
    },
    status: 101,
    headers: {},
    body: events,
  };
  await writeFile(path.join(outDir, `${name}.json`), JSON.stringify(fixture, null, 2) + "\n");
  console.log(`WS   ${name}  ${String(events.length)} events`);
}

/** Real lab jobs (synthetic mode: generated vectors through the real firewall, seconds each). */
async function recordLab() {
  const long = {
    mode: "synthetic",
    n_clients: 20,
    attacker_ratio: 0.4,
    dirichlet_alpha: 0.5,
    attack: "backdoor",
    rounds: 5,
    seed: 1,
  };
  const first = await record("lab-create", LAB_JOBS, {}, { method: "POST", body: long });
  const firstId = field(first.body, "id") as string;
  // Submitted while the first job runs: the API answers 409 and names the running job.
  await record("lab-create-conflict", LAB_JOBS, {}, { method: "POST", body: { ...long, seed: 2 } });
  await record("lab-cancel", `${LAB_JOBS}/${firstId}`, {}, { method: "DELETE" });
  await record("lab-job-cancelled", `${LAB_JOBS}/${firstId}`);

  const short = {
    mode: "synthetic",
    n_clients: 10,
    attacker_ratio: 0.4,
    dirichlet_alpha: 0.5,
    attack: "backdoor",
    rounds: 2,
    seed: 0,
  };
  let doneId = "";
  await recordEvents("events-lab-job", "", async () => {
    const done = await record("lab-create-short", LAB_JOBS, {}, { method: "POST", body: short });
    doneId = field(done.body, "id") as string;
    for (let i = 0; i < 120; i++) {
      const r = await fetch(`${apiBase}${LAB_JOBS}/${doneId}`);
      const job = (await r.json()) as { status: string };
      if (job.status !== "queued" && job.status !== "running") break;
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  });
  // A since_seq far beyond the buffer: the API answers with one resync event.
  await recordEvents("events-resync", "?since_seq=999999999", () => Promise.resolve(), 500);
  await record("lab-job", `${LAB_JOBS}/${doneId}`);
  await record("lab-jobs", LAB_JOBS);
  await record("lab-job-missing", `${LAB_JOBS}/no-such-job`);
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
