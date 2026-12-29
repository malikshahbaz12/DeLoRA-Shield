/**
 * Record real API responses into src/test/fixtures/ (I-16, ADR-008).
 *
 * Usage (with the API and a worker running, e.g. `make api` and `make worker`):
 *   npm run record-fixtures -- [--api http://127.0.0.1:8000] [--exp <experiment id>] [--round <round id>]
 *
 * Every fixture is a response the API actually returned: status, the headers the UI reads, and the
 * body, unchanged. MSW (src/test/msw/handlers.ts) serves them back by method, path and query, so
 * unit tests never contain invented numbers. Error responses (e.g. 403 lab-disabled) are recorded
 * too, because the UI must render them.
 */
import { mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import { hostname } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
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
    /**
     * A second lab-enabled API on its own DATABASE_URL, with one worker whose pid is given by
     * --interrupt-worker-pid: records a real interrupted job (the worker is sent SIGTERM mid-run),
     * its retry, and capabilities with no worker online.
     */
    "api-interrupt": { type: "string" },
    "interrupt-worker-pid": { type: "string" },
    /** Record Studio scenarios, nodes, presets and a full session (needs a running worker). */
    studio: { type: "boolean", default: false },
    /**
     * Keep the other fixtures and record only the Studio ones plus capabilities (with
     * --api-no-lab: the 403 answer; with --api-no-worker: capabilities with no worker online).
     */
    "only-studio": { type: "boolean", default: false },
    /**
     * Keep the other fixtures and ask these recorded GET requests again, e.g. --again results,audit
     * after the API gained a field.
     */
    again: { type: "string" },
    /**
     * Keep the other fixtures and record only the audit log: the current scoring, one policy, a
     * page of an earlier scoring, and the export in both formats.
     */
    "only-audit": { type: "boolean", default: false },
    /** Keep the other fixtures and record only "how a model was made" (IF-API-22). */
    "only-lineage": { type: "boolean", default: false },
    /**
     * Keep the other fixtures and record the answer to any one GET request under a name; may be
     * given more than once. For runs of another kind than the recorded one:
     *   --get "round-small=/api/v1/experiments/<run>/rounds/<round>"
     */
    get: { type: "string", multiple: true },
    /**
     * Keep the other fixtures and record what the Chain page asks a chain, with its answers, into
     * src/test/chain-rpc.json. Needs a local Anvil with the contracts and an API that knows it:
     *   --only-chain http://127.0.0.1:8545
     */
    "only-chain": { type: "string" },
    /** Keep the other fixtures and record only GET /results. */
    "only-results": { type: "boolean", default: false },
    /** Keep the other fixtures and record only the attack monitor (P5-08). */
    "only-attacks": { type: "boolean", default: false },
    /** Keep the other fixtures and record only the audit log read from its end (newest first). */
    "only-audit-newest": { type: "boolean", default: false },
    /** An API whose RUNS_DIR holds runs judged with policies/attribution.yaml. */
    "api-attribution": { type: "string" },
    "api-no-worker": { type: "string" },
    /** Keep the other fixtures and record only capabilities (runs no job). */
    "only-capabilities": { type: "boolean", default: false },
    /**
     * I-33: an API in server mode (DELORA_MODE=server) with an Admin created by
     * `delora-admin create-user`. Its username is --server-admin; the password is read from the
     * DELORA_RECORD_PASSWORD environment variable (never from the command line). The recorder
     * creates one Viewer, Analyst and Operator with that password if they do not exist.
     */
    "api-server": { type: "string" },
    "server-admin": { type: "string", default: "admin" },
    /** Keep the other fixtures and record only the account ones (local /auth/me, --api-server). */
    "only-auth": { type: "boolean", default: false },
    /**
     * Keep the other fixtures, do a day of work in server mode (--api-server, on a database made
     * for it) and record its log and the accounts after it. Takes some minutes: the sign-in limit
     * is waited for.
     */
    "only-activity": { type: "boolean", default: false },
    /**
     * I-34: keep the other fixtures and record only readiness and the Admin System page (with
     * --api-no-worker: readiness with no worker online).
     */
    "only-ops": { type: "boolean", default: false },
  },
});
const apiBase = values.api.replace(/\/+$/, "");

export interface Fixture {
  name: string;
  request: {
    method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
    path: string;
    query: Record<string, string>;
    body?: unknown;
  };
  status: number;
  headers: Record<string, string>;
  body: unknown;
}

const KEPT_HEADERS = ["content-type", "x-request-id"];
const RECORDING_HOST = "recording-host";

async function record(
  name: string,
  apiPath: string,
  query: Record<string, string> = {},
  init: {
    method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
    body?: unknown;
    base?: string;
    /** A signed-in session (server mode): its cookie and CSRF token are sent. */
    session?: Session;
  } = {},
) {
  const method = init.method ?? "GET";
  const url = new URL((init.base ?? apiBase) + apiPath);
  for (const [k, v] of Object.entries(query)) url.searchParams.set(k, v);
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers["content-type"] = "application/json";
  if (init.session !== undefined) {
    headers.cookie = init.session.cookie;
    headers["x-csrf-token"] = init.session.csrf;
  }
  const response = await fetch(url, {
    method,
    headers,
    ...(init.body === undefined ? {} : { body: JSON.stringify(init.body) }),
  });
  // The recording machine's name (worker ids, the System page's host column) is replaced, so a
  // committed fixture never names it. Nothing else in a response is changed.
  const text = (await response.text()).replaceAll(hostname(), RECORDING_HOST);
  const kept: Record<string, string> = {};
  for (const key of KEPT_HEADERS) {
    const value = response.headers.get(key);
    if (value !== null) kept[key] = value;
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
    headers: kept,
    // JSON answers are stored parsed; files (a YAML scenario, an HTML report) as text.
    body:
      text === ""
        ? null
        : /[/+]json\b/.test(response.headers.get("content-type") ?? "") // not x-ndjson, a file
          ? (JSON.parse(text) as unknown)
          : text,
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

async function recordOps() {
  await record("readyz", "/api/v1/readyz");
  await record("admin-system", "/api/v1/admin/system");
  // ADR-023: off by default, and the API says so (403 live-disabled)
  await record("live-runs", "/api/v1/live/runs");
  if (values["api-no-worker"] !== undefined) {
    const base = values["api-no-worker"].replace(/\/+$/, "");
    await record("readyz-no-worker", "/api/v1/readyz", {}, { base });
  }
}

/** P5-08: the attack monitor of the recorded run, and of a run whose policy names attacks. */
async function recordAttacks(exp: string) {
  await record("attacks", `/api/v1/runs/${encodeURIComponent(exp)}/attacks`);
  const base = values["api-attribution"]?.replace(/\/+$/, "");
  if (base === undefined) return;
  const runs = (await (await fetch(`${base}/api/v1/experiments`)).json()) as {
    items: { id: string }[];
  };
  for (const [i, run] of runs.items.entries()) {
    const name = `attacks-attributed${i === 0 ? "" : `-${String(i + 1)}`}`;
    await record(name, `/api/v1/runs/${encodeURIComponent(run.id)}/attacks`, {}, { base });
  }
}

/** The audit log newest first: the live tail and the page of older records after it. */
async function recordAuditNewest(exp: string) {
  const at = `/api/v1/experiments/${encodeURIComponent(exp)}/audit`;
  const newest = await record("audit-newest", at, { order: "desc" });
  const next = field(newest.body, "next_cursor");
  if (typeof next === "number") {
    await record("audit-newest-page2", at, { order: "desc", cursor: String(next) });
  }
}

/** IF-API-9 and IF-API-23: which scoring counts, one policy's records, and the log as a file. */
async function recordAudit(exp: string) {
  const at = `/api/v1/experiments/${encodeURIComponent(exp)}/audit`;
  await record("audit-current", at, { scoring: "current" });
  await record("audit-policy", at, { policy: "0.2.0" });
  // The record a link to one line opens, whatever page of the log is on screen.
  const newest = await record("audit-newest", at, { order: "desc" });
  const [last] = field(newest.body, "items") as { line: number }[];
  if (last === undefined) throw new Error(`the audit log of ${exp} is empty`);
  await record("audit-line", at, { cursor: String(last.line), limit: "1" });
  await record("audit-export-csv", `${at}/export`, { format: "csv", scoring: "current" });
  await record("audit-export-jsonl", `${at}/export`, { format: "jsonl", scoring: "current" });
}

/** IF-API-22 of the recorded run's round. */
async function recordLineage(exp: string, round: string) {
  const run = `/api/v1/experiments/${encodeURIComponent(exp)}`;
  await record("lineage", `${run}/rounds/${encodeURIComponent(round)}/lineage`);
}

/** name=/api/v1/path?query pairs, each recorded under its name. */
async function recordNamed(pairs: string[]) {
  for (const pair of pairs) {
    const [, name, at] = /^([a-z0-9.-]+)=(\/api\/.+)$/.exec(pair) ?? [];
    if (name === undefined || at === undefined) {
      throw new Error(`--get: ${pair} is not name=/api/v1/...`);
    }
    const url = new URL(at, apiBase);
    await record(name, url.pathname, Object.fromEntries(url.searchParams));
  }
}

/** The same questions again, for fixtures whose answers gained a field. */
async function recordAgain(names: string[]) {
  for (const name of names) {
    const old = JSON.parse(await readFile(path.join(outDir, `${name}.json`), "utf8")) as Fixture;
    if (old.request.method !== "GET") throw new Error(`${name} is not a GET request`);
    const now = await record(name, old.request.path, old.request.query);
    if (now.status !== old.status) {
      throw new Error(`${name}: ${String(old.status)} before, ${String(now.status)} now`);
    }
  }
}

async function recordCapabilities() {
  await record("capabilities", "/api/v1/capabilities");
  if (values["api-no-worker"] !== undefined) {
    const base = values["api-no-worker"].replace(/\/+$/, "");
    await record("capabilities-no-worker", "/api/v1/capabilities", {}, { base });
  }
}

/**
 * Every call of the page's own reading function, with the node's answer. A contract's code is cut
 * to its first bytes: the page only asks whether there is any.
 */
async function recordChain(rpc: string) {
  // The console's sources have their own compiler settings, so they are loaded, not imported.
  const source = pathToFileURL(path.resolve(here, "../src/components/chain/readChain.ts")).href;
  const { readChain } = (await import(source)) as {
    readChain: (status: unknown, url: string) => Promise<unknown>;
  };
  const answer = await fetch(`${apiBase}/api/v1/chain/status`);
  const status = (await answer.json()) as { contracts: Record<string, string> };
  const calls: string[] = [];
  const plain = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const response = await plain(input, init);
    const { method, params = [] } = JSON.parse(init?.body as string) as {
      method: string;
      params?: unknown[];
    };
    const { result } = (await response.clone().json()) as { result: unknown };
    const kept = method === "eth_getCode" ? (result as string).slice(0, 66) : result;
    calls.push(JSON.stringify({ method, params, result: kept }));
    return response;
  };
  await readChain(status, rpc);
  globalThis.fetch = plain;
  await writeFile(
    path.resolve(outDir, "../chain-rpc.json"),
    `{"rpc":${JSON.stringify(rpc)},"calls":[\n${calls.join(",\n")}\n]}\n`,
  );
  console.log(`chain-rpc: ${String(calls.length)} calls`);
}

async function main() {
  await mkdir(outDir, { recursive: true });
  if (values["only-chain"] !== undefined) {
    await recordChain(values["only-chain"]);
    return;
  }
  if (values["only-ops"]) {
    await recordOps();
    return;
  }
  if (values["only-activity"]) {
    if (values["api-server"] === undefined) throw new Error("--only-activity needs --api-server");
    await recordActivity(values["api-server"]);
    return;
  }
  if (values["only-auth"]) {
    await record("auth-me", "/api/v1/auth/me");
    if (values["api-server"] !== undefined) await recordServer(values["api-server"]);
    return;
  }
  if (values.get !== undefined) {
    await recordNamed(values.get);
    return;
  }
  if (values.again !== undefined) {
    await recordAgain(values.again.split(","));
    return;
  }
  if (values["only-audit"]) {
    await recordAudit(values.exp);
    return;
  }
  if (values["only-lineage"]) {
    await recordLineage(values.exp, values.round ?? "round-000");
    return;
  }
  if (values["only-results"]) {
    await record("results", "/api/v1/results");
    return;
  }
  if (values["only-attacks"]) {
    await recordAttacks(values.exp);
    return;
  }
  if (values["only-audit-newest"]) {
    await recordAuditNewest(values.exp);
    return;
  }
  if (values["only-capabilities"]) {
    await recordCapabilities();
    return;
  }
  if (values["only-studio"]) {
    await recordCapabilities();
    if (values["api-no-lab"] !== undefined) {
      await record("studio-scenarios-disabled", `${STUDIO}/scenarios`, NEWEST, {
        base: values["api-no-lab"],
      });
    }
    await recordStudio();
    return;
  }
  for (const file of await readdir(outDir)) {
    if (file.endsWith(".json")) await rm(path.join(outDir, file));
  }

  const exp = values.exp;
  const e = encodeURIComponent(exp);

  await record("health", "/api/v1/health");
  await record("auth-me", "/api/v1/auth/me");
  await record("system", "/api/v1/system");
  await record("chain-status", "/api/v1/chain/status");
  await record("capabilities", "/api/v1/capabilities");
  await recordOps();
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
  await recordAttacks(exp);
  const audit = await record("audit", `/api/v1/experiments/${e}/audit`);
  const next = field(audit.body, "next_cursor");
  if (typeof next === "number") {
    await record("audit-page2", `/api/v1/experiments/${e}/audit`, { cursor: String(next) });
  }
  await recordAuditNewest(exp);
  await recordAudit(exp);
  await recordLineage(exp, roundId);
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
  if (values.studio) await recordStudio();
  if (values["api-no-lab"] !== undefined) {
    await record("studio-scenarios-disabled", `${STUDIO}/scenarios`, NEWEST, {
      base: values["api-no-lab"],
    });
  }
  if (values["api-server"] !== undefined) await recordServer(values["api-server"]);
  if (values["api-interrupt"] !== undefined) {
    const pid = Number(values["interrupt-worker-pid"]);
    if (!Number.isInteger(pid)) throw new Error("--api-interrupt needs --interrupt-worker-pid");
    await recordInterrupted(values["api-interrupt"].replace(/\/+$/, ""), pid);
  }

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

async function poll<T>(
  url: string,
  done: (body: T) => boolean,
  tries = 600,
  everyMs = 500,
): Promise<T> {
  for (let i = 0; i < tries; i++) {
    const body = (await (await fetch(url)).json()) as T;
    if (done(body)) return body;
    await new Promise((resolve) => setTimeout(resolve, everyMs));
  }
  throw new Error(`timed out waiting on ${url}`);
}

/**
 * A real interrupted job: a real-mode run (minutes) is started, its worker is stopped with SIGTERM
 * once the job is running, and the worker marks the job interrupted. Then the retry (202) and a
 * second retry of the now-queued job (409) are recorded, and the queued retry is cancelled.
 */
async function recordInterrupted(base: string, workerPid: number) {
  const request = {
    mode: "real",
    n_clients: 6,
    attacker_ratio: 0.4,
    dirichlet_alpha: 0.5,
    attack: "backdoor",
    rounds: 1,
    seed: 3,
  };
  const created = await fetch(base + LAB_JOBS, {
    method: "POST",
    body: JSON.stringify(request),
    headers: { "content-type": "application/json" },
  });
  if (created.status !== 202) throw new Error(`interrupt API answered ${String(created.status)}`);
  const id = field(await created.json(), "id") as string;
  await poll<{ status: string; step: string | null }>(
    `${base}${LAB_JOBS}/${id}`,
    (j) => j.status === "running" && j.step !== null,
  );
  process.kill(workerPid, "SIGTERM");
  await poll<{ status: string }>(`${base}${LAB_JOBS}/${id}`, (j) => j.status === "interrupted");
  await record("lab-job-interrupted", `${LAB_JOBS}/${id}`, {}, { base });
  await record("capabilities-no-worker", "/api/v1/capabilities", {}, { base });
  await record("lab-retry", `${LAB_JOBS}/${id}/retry`, {}, { method: "POST", base });
  await record("lab-retry-conflict", `${LAB_JOBS}/${id}/retry`, {}, { method: "POST", base });
  await fetch(`${base}${LAB_JOBS}/${id}`, { method: "DELETE" });
}

// ---------------------------------------------------------------- Studio (I-29..I-31)

const STUDIO = "/api/v1/studio";
type Json = Record<string, unknown>;

// ---------------------------------------------------------------- accounts (I-33)

interface Session {
  cookie: string;
  csrf: string;
}

async function signIn(base: string, username: string, password: string): Promise<Session> {
  const response = await fetch(`${base}/api/v1/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) throw new Error(`sign-in as ${username} answered ${String(response.status)}`);
  const setCookie = response.headers.get("set-cookie") ?? "";
  const cookie = setCookie.split(";")[0] ?? "";
  const me = (await response.json()) as { csrf_token: string };
  return { cookie, csrf: me.csrf_token };
}

/** The server-mode API and its Admin. The password never stands on the command line. */
function serverMode(rawBase: string) {
  const password = process.env.DELORA_RECORD_PASSWORD;
  if (password === undefined || password === "") {
    throw new Error("--api-server needs DELORA_RECORD_PASSWORD (the Admin's password)");
  }
  return { base: rawBase.replace(/\/+$/, ""), password, admin: values["server-admin"] };
}

/**
 * A day of work in server mode, done through the API itself: sign-ins that fail and a lockout,
 * accounts changed, networks built, runs started and stopped, files taken. The steps are ours;
 * every line of the log and every account is what the API wrote.
 */
async function recordActivity(rawBase: string) {
  const { base, password, admin } = serverMode(rawBase);
  /** One request, sent again when a limit asks for patience; `ok: false` is an answer too. */
  const call = async (who: Session | null, method: string, at: string, body?: unknown) => {
    for (;;) {
      const response = await fetch(`${base}/api/v1${at}`, {
        method,
        headers: {
          ...(body === undefined ? {} : { "content-type": "application/json" }),
          ...(who === null ? {} : { cookie: who.cookie, "x-csrf-token": who.csrf }),
        },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      if (response.status !== 429) return response;
      const wait = Number(response.headers.get("retry-after") ?? "60") + 1;
      await new Promise((done) => setTimeout(done, wait * 1000));
    }
  };
  const attempt = (username: string, word: string) =>
    call(null, "POST", "/auth/login", { username, password: word });
  const enter = async (username: string, word = password): Promise<Session> => {
    const response = await attempt(username, word);
    if (!response.ok) throw new Error(`${username}: sign-in answered ${String(response.status)}`);
    const me = (await response.json()) as { csrf_token: string };
    return {
      cookie: (response.headers.get("set-cookie") ?? "").split(";")[0] ?? "",
      csrf: me.csrf_token,
    };
  };
  const done = async (who: Session, method: string, at: string, body?: unknown): Promise<Json> => {
    const response = await call(who, method, at, body);
    if (!response.ok) {
      throw new Error(`${method} ${at} answered ${String(response.status)}`);
    }
    const text = await response.text();
    const json = /[/+]json\b/.test(response.headers.get("content-type") ?? "");
    return json && text !== "" ? (JSON.parse(text) as Json) : {};
  };

  const root = await enter(admin);
  const ids: Record<string, string> = {};
  for (const username of ["viewer-1", "analyst-1", "operator-1", "operator-2"]) {
    const role = username.split("-")[0];
    const user = await done(root, "POST", "/admin/users", { username, password, role });
    ids[username] = user.id as string;
  }
  await attempt("root", "not-the-password"); // nobody has this name
  await attempt("viewer-1", "not-the-password");

  const analyst = await enter("analyst-1");
  const exp = encodeURIComponent(values.exp);
  await done(analyst, "GET", `/experiments/${exp}/audit/export?format=csv&verdict=QUARANTINE`);
  await done(analyst, "GET", `/experiments/${exp}/audit/export?format=jsonl`);

  const operator = await enter("operator-1");
  const made = await done(operator, "POST", "/studio/presets/sybil-40/instantiate", { seed: 7 });
  const scenario = `/studio/scenarios/${made.id as string}`;
  await done(operator, "PATCH", scenario, { name: "Ring of eight", mode: "synthetic" });
  const node = { node_id: "guest-1", designated_role: "honest", join_round: 0 };
  await done(operator, "POST", `${scenario}/nodes`, node);
  await done(operator, "PATCH", `${scenario}/nodes/guest-1`, { join_round: 1 });
  await done(operator, "DELETE", `${scenario}/nodes/guest-1`);
  const copy = await done(operator, "POST", `${scenario}/duplicate`);
  await done(operator, "DELETE", `/studio/scenarios/${copy.id as string}`);
  await done(operator, "GET", `${scenario}/export`);
  const started = await done(operator, "POST", "/studio/sessions", { scenario_id: made.id });
  const session = `/studio/sessions/${started.id as string}`;
  await done(operator, "POST", `${session}/run`, { rounds: 1 });
  await done(operator, "POST", `${session}/pause`);
  await done(operator, "GET", `${session}/report`);
  await done(operator, "GET", `${session}/export?table=scoreboard&format=csv`);
  await done(operator, "POST", `${session}/stop`);
  const comparison = await done(operator, "POST", "/studio/comparisons", { scenario_id: made.id });
  await done(operator, "POST", `/studio/comparisons/${comparison.id as string}/stop`);
  const job = await done(operator, "POST", "/lab/jobs", {
    mode: "synthetic",
    n_clients: 10,
    attacker_ratio: 0.3,
    dirichlet_alpha: 0.5,
    attack: "backdoor",
    rounds: 1,
    seed: 3,
  });
  await done(operator, "DELETE", `/lab/jobs/${job.id as string}`);
  const wrong = { current_password: "not-the-password", new_password: `${password}-new` };
  await call(operator, "POST", "/auth/password", wrong);
  await done(operator, "POST", "/auth/password", { ...wrong, current_password: password });
  await done(operator, "POST", "/auth/logout");

  // Ten wrong passwords lock an account; the right one is then refused as well.
  for (let i = 0; i < 10; i++) await attempt("operator-2", "not-the-password");
  await attempt("operator-2", password);
  await done(root, "PATCH", `/admin/users/${ids["operator-2"] ?? ""}`, { unlock: true });
  for (let i = 0; i < 10; i++) await attempt("operator-2", "not-the-password");
  await done(root, "PATCH", `/admin/users/${ids["viewer-1"] ?? ""}`, { role: "analyst" });
  await done(root, "PATCH", `/admin/users/${ids["analyst-1"] ?? ""}`, { disabled: true });
  await done(root, "PATCH", `/admin/users/${ids["operator-1"] ?? ""}`, { password });
  await done(root, "GET", "/admin/user-actions/export?format=csv&action=auth.");

  const page = { limit: "100", offset: "0" };
  const as = { base, session: root };
  await record("admin-user-actions-day", "/api/v1/admin/user-actions", page, as);
  await record("admin-users-day", "/api/v1/admin/users", {}, as);
}

/**
 * Server mode: the signed-out answers, a failed sign-in, /auth/me for every role, the Users and
 * User activity pages, a refused weak password, a role refusal and per-user preferences.
 */
async function recordServer(rawBase: string) {
  const { base, password, admin } = serverMode(rawBase);
  await record("auth-me-signed-out", "/api/v1/auth/me", {}, { base });
  await record("experiments-unauthenticated", "/api/v1/experiments", {}, { base });
  await record(
    "auth-login-failed",
    "/api/v1/auth/login",
    {},
    { base, method: "POST", body: { username: admin, password: "not-the-password" } },
  );
  const root = await signIn(base, admin, password);
  for (const role of ["viewer", "analyst", "operator"]) {
    const response = await fetch(`${base}/api/v1/admin/users`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        cookie: root.cookie,
        "x-csrf-token": root.csrf,
      },
      body: JSON.stringify({ username: `${role}-1`, password, role }),
    });
    if (!response.ok && response.status !== 409) {
      throw new Error(`creating ${role}-1 answered ${String(response.status)}`);
    }
  }
  await record(
    "admin-user-weak-password",
    "/api/v1/admin/users",
    {},
    {
      base,
      method: "POST",
      session: root,
      body: { username: "weak-1", password: "password1234", role: "viewer" },
    },
  );
  await record("auth-me-admin", "/api/v1/auth/me", {}, { base, session: root });
  for (const role of ["viewer", "analyst", "operator"]) {
    const session = await signIn(base, `${role}-1`, password);
    await record(`auth-me-${role}`, "/api/v1/auth/me", {}, { base, session });
    if (role === "analyst") {
      await record(
        "preferences-saved",
        "/api/v1/me/preferences",
        {},
        {
          base,
          method: "PUT",
          session,
          body: {
            views: {
              clients: [
                {
                  name: "Quarantined only",
                  filters: { verdict: "QUARANTINE" },
                  hidden: [],
                  density: "compact",
                  sizing: {},
                },
              ],
            },
          },
        },
      );
      await record("preferences", "/api/v1/me/preferences", {}, { base, session });
    }
    if (role === "viewer") {
      await record(
        "studio-create-forbidden",
        `${STUDIO}/scenarios`,
        {},
        { base, method: "POST", session, body: { name: "refused" } },
      );
    }
  }
  await record("admin-users", "/api/v1/admin/users", {}, { base, session: root });
  await record(
    "admin-user-actions",
    "/api/v1/admin/user-actions",
    { limit: "100", offset: "0" },
    { base, session: root },
  );
  await record(
    "admin-user-actions-auth",
    "/api/v1/admin/user-actions",
    { limit: "100", offset: "0", action: "auth." },
    { base, session: root },
  );
}

async function send(method: "POST" | "PATCH" | "DELETE", apiPath: string, body?: unknown) {
  const response = await fetch(apiBase + apiPath, {
    method,
    ...(body === undefined
      ? {}
      : { body: JSON.stringify(body), headers: { "content-type": "application/json" } }),
  });
  if (!response.ok) throw new Error(`${method} ${apiPath} answered ${String(response.status)}`);
  return (await response.json()) as Json;
}

/** The profile the console sends for a malicious ring (every field, as the form does). */
function ringProfile(ring: string) {
  return {
    sample_count: 200,
    data_profile: { kind: "iid", alpha: 0.1 },
    attack: "backdoor",
    attack_params: {
      trigger: "cf",
      trigger_placement: "start",
      poison_fraction: 0.3,
      target_label: 0,
      sybil_mode: "shared_trigger_own_data",
      poison_source: "non_target",
    },
    ring_id: ring,
    start_round: 0,
    identity_rotation: false,
  };
}

async function settled(id: string, until: (s: Json) => boolean) {
  return poll<Json>(`${apiBase}${STUDIO}/sessions/${id}`, until, 600, 200);
}

/** What the Studio asks of a list at first. */
const NEWEST = { limit: "50" };

/**
 * Real Studio responses: presets, scenarios and node edits (with the API's warnings and a 422
 * range rejection), and a full session in which an 8-node Sybil ring joins a 12-node network at
 * round 3, recorded with its live events. Every scenario says that it is synthetic: the API's own
 * default is real training, which would take hours here.
 */
async function recordStudio() {
  await record("studio-presets", `${STUDIO}/presets`);
  const a = await record(
    "studio-instantiate",
    `${STUDIO}/presets/sybil-40/instantiate`,
    {},
    { method: "POST", body: { seed: 7, name: "Sybil 40%", mode: "synthetic" } },
  );
  const aId = field(a.body, "id") as string;
  await record(
    "studio-instantiate-unavailable",
    `${STUDIO}/presets/identity-rotation/instantiate`,
    {},
    {
      method: "POST",
      body: {},
    },
  );

  // B: the 20-node, 40% Sybil network built by hand (12 honest, then an 8-node ring).
  const b = await record(
    "studio-scenario-create",
    `${STUDIO}/scenarios`,
    {},
    {
      method: "POST",
      body: { name: "Untitled scenario", mode: "synthetic" },
    },
  );
  const bId = field(b.body, "id") as string;
  await record("studio-scenario-empty", `${STUDIO}/scenarios/${bId}`);
  await record(
    "studio-bulk-honest",
    `${STUDIO}/scenarios/${bId}/nodes/bulk`,
    {},
    {
      method: "POST",
      body: { count: 12, id_prefix: "node", designated_role: "honest", join_round: 0 },
    },
  );
  await record(
    "studio-bulk-ring",
    `${STUDIO}/scenarios/${bId}/nodes/bulk`,
    {},
    {
      method: "POST",
      body: {
        count: 8,
        id_prefix: "sybil",
        designated_role: "malicious",
        join_round: 0,
        profile: ringProfile("ring-a"),
      },
    },
  );
  await record(
    "studio-node-invalid",
    `${STUDIO}/scenarios/${bId}/nodes`,
    {},
    {
      method: "POST",
      body: { node_id: "node-21", designated_role: "honest", profile: { sample_count: 5 } },
    },
  );
  await record("studio-scenario", `${STUDIO}/scenarios/${bId}`);
  await record(
    "studio-scenario-patch",
    `${STUDIO}/scenarios/${aId}`,
    {},
    {
      method: "PATCH",
      body: { name: "Sybil 40% (seed 7)" },
    },
  );
  // Somebody who read it before that change saves too.
  await record(
    "studio-scenario-changed",
    `${STUDIO}/scenarios/${aId}`,
    {},
    {
      method: "PATCH",
      body: { rounds: 9, expected_revision: field(a.body, "revision") },
    },
  );
  const dup = await record(
    "studio-scenario-duplicate",
    `${STUDIO}/scenarios/${aId}/duplicate`,
    {},
    {
      method: "POST",
    },
  );
  await record(
    "studio-scenario-delete",
    `${STUDIO}/scenarios/${field(dup.body, "id") as string}`,
    {},
    {
      method: "DELETE",
    },
  );

  // C: warnings (a one-node ring, then more than 60% malicious) and single-node edits.
  const c = await send("POST", `${STUDIO}/scenarios`, {
    name: "Warnings",
    mode: "synthetic",
    rounds: 3,
  });
  const cId = c.id as string;
  await record(
    "studio-node-add",
    `${STUDIO}/scenarios/${cId}/nodes`,
    {},
    {
      method: "POST",
      body: { node_id: "h-01", designated_role: "honest" },
    },
  );
  await send("POST", `${STUDIO}/scenarios/${cId}/nodes`, {
    node_id: "solo",
    designated_role: "malicious",
    profile: ringProfile("lonely"),
  });
  await send("POST", `${STUDIO}/scenarios/${cId}/nodes/bulk`, {
    count: 2,
    id_prefix: "r2",
    designated_role: "malicious",
    profile: ringProfile("ring-b"),
  });
  await record("studio-scenario-warnings", `${STUDIO}/scenarios/${cId}`);
  await record(
    "studio-node-patch",
    `${STUDIO}/scenarios/${cId}/nodes/h-01`,
    {},
    {
      method: "PATCH",
      body: { join_round: 1 },
    },
  );
  await record(
    "studio-node-delete",
    `${STUDIO}/scenarios/${cId}/nodes/r2-02`,
    {},
    {
      method: "DELETE",
    },
  );

  // D: 12 honest nodes, 6 rounds; the session adds an 8-node ring before round 3.
  const d = await send("POST", `${STUDIO}/scenarios`, {
    name: "Late ring",
    mode: "synthetic",
    rounds: 6,
    seed: 3,
  });
  const dId = d.id as string;
  await send("POST", `${STUDIO}/scenarios/${dId}/nodes/bulk`, { count: 12, id_prefix: "node" });
  const started = await record(
    "studio-session-start",
    `${STUDIO}/sessions`,
    {},
    {
      method: "POST",
      body: { scenario_id: dId },
    },
  );
  const sId = field(started.body, "id") as string;
  const S = `${STUDIO}/sessions/${sId}`;
  await record("studio-session-ready", S);
  await record("studio-session-step", `${S}/step`, {}, { method: "POST" });
  await settled(sId, (x) => x.status === "paused" && x.current_round === 1);
  await record("studio-session-r1", S);
  await record("studio-rounds-r1", `${S}/rounds`);
  await record("studio-scoreboard-r1", `${S}/scoreboard`);
  await record("studio-timeline-r1", `${S}/timeline`);
  await record("studio-session-run", `${S}/run`, {}, { method: "POST", body: { rounds: 2 } });
  await settled(sId, (x) => x.status === "paused" && x.current_round === 3);
  await record(
    "studio-session-bulk",
    `${S}/nodes/bulk`,
    {},
    {
      method: "POST",
      body: {
        count: 8,
        id_prefix: "sybil",
        designated_role: "malicious",
        join_round: 0,
        profile: ringProfile("ring-a"),
      },
    },
  );
  await record("studio-session-r3", S);
  await recordEvents("events-studio", "", async () => {
    await record("studio-session-resume", `${S}/resume`, {}, { method: "POST" });
    await settled(sId, (x) => x.status === "finished");
  });
  await record("studio-session", S);
  await record("studio-rounds", `${S}/rounds`);
  await record("studio-scoreboard", `${S}/scoreboard`);
  await record("studio-timeline", `${S}/timeline`);
  await record("studio-session-step-ended", `${S}/step`, {}, { method: "POST" });
  const exp = encodeURIComponent(`studio--${sId}`);
  await record("studio-projection", `/api/v1/experiments/${exp}/rounds/round-005/projection`);

  // A second session on D, stopped before it runs.
  const s2 = await send("POST", `${STUDIO}/sessions`, { scenario_id: dId });
  await record(
    "studio-session-stop",
    `${STUDIO}/sessions/${s2.id as string}/stop`,
    {},
    {
      method: "POST",
    },
  );

  // I-32: scenario files. B's file: a dry run as a new scenario, the same file re-imported onto
  // C (a real diff), an import that creates a scenario, and a file the API refuses.
  const file = (await record("studio-scenario-export", `${STUDIO}/scenarios/${bId}/export`))
    .body as string;
  await record(
    "studio-import-dry",
    `${STUDIO}/scenarios/import`,
    {},
    { method: "POST", body: { yaml: file, dry_run: true } },
  );
  await record(
    "studio-reimport-dry",
    `${STUDIO}/scenarios/${cId}/import`,
    {},
    { method: "POST", body: { yaml: file, dry_run: true } },
  );
  await record(
    "studio-import",
    `${STUDIO}/scenarios/import`,
    {},
    { method: "POST", body: { yaml: file, dry_run: false } },
  );
  await record(
    "studio-import-invalid",
    `${STUDIO}/scenarios/import`,
    {},
    {
      method: "POST",
      body: { yaml: "schema_version: 2\nkind: delora-studio-scenario\n", dry_run: true },
    },
  );

  // I-32: an aggregator comparison of B (12 honest, an 8-node ring), every arm run to the end.
  const cmp = await record(
    "studio-comparison-create",
    `${STUDIO}/comparisons`,
    {},
    { method: "POST", body: { scenario_id: bId } },
  );
  const cmpId = field(cmp.body, "id") as string;
  await poll<Json>(
    `${apiBase}${STUDIO}/comparisons/${cmpId}`,
    (x) => x.status !== "running",
    600,
    200,
  );
  const done = await record("studio-comparison", `${STUDIO}/comparisons/${cmpId}`);
  await record("studio-comparisons", `${STUDIO}/comparisons`, NEWEST);
  const arms = field(done.body, "arms") as { arm: { id: string }; session: { id: string } }[];
  const baseline = arms.find((a) => a.arm.id === "fedavg")?.session.id ?? "";
  await record("studio-session-baseline", `${STUDIO}/sessions/${baseline}`);
  await record("studio-rounds-baseline", `${STUDIO}/sessions/${baseline}/rounds`);
  await record("studio-scoreboard-baseline", `${STUDIO}/sessions/${baseline}/scoreboard`);
  await record("studio-timeline-baseline", `${STUDIO}/sessions/${baseline}/timeline`);
  await record(
    "studio-arm-node-refused",
    `${STUDIO}/sessions/${baseline}/nodes`,
    {},
    { method: "POST", body: { node_id: "late-01", designated_role: "honest" } },
  );

  await record("studio-sessions", `${STUDIO}/sessions`, NEWEST);
  await record("studio-session-names", `${STUDIO}/session-names`);
  await record("studio-scenarios", `${STUDIO}/scenarios`, NEWEST);
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
