/**
 * Load on a running server (P6-08), with k6 (https://k6.io, a test tool; no part of the product):
 *
 *   read     READERS people (50) who open one page after the other and look at each for 1 to 3 s;
 *            they do not all begin in the same moment
 *   live     LISTENERS pages (50) that only keep the live connection open
 *   runs     one quick run (fast preview) every 5 s, followed until it has finished
 *   signin   6 sign-ins a minute; the server allows 10 from one address
 *   together after all that: the same READERS open the first page in the same moment, once, as
 *            open consoles do when a server is back. Nobody promised a time for that; it is shown
 *
 * scripts/server_drill.py starts a server of its own, runs this file against it and removes it again.
 * By hand, against a server that is yours (it starts quick runs there):
 *
 *   docker run --rm -i --network host -e BASE=https://localhost -e K6_USER=... -e K6_PASSWORD=... \
 *     -v "$PWD/deploy/k6:/w:ro" grafana/k6:2.4.0 run /w/load.js
 *
 * The account needs the role Operator and no second factor. For the certificate of a laboratory
 * server mount its root and set SSL_CERT_FILE. OUT=file also writes the figures as JSON.
 */
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";
import { WebSocket } from "k6/websockets";

const BASE = (__ENV.BASE || "https://localhost").replace(/\/$/, "");
const API = `${BASE}/api/v1`;
const READERS = Number(__ENV.READERS || 50);
const LISTENERS = Number(__ENV.LISTENERS || 50);
const SECONDS = Number(__ENV.SECONDS || 60);
const RUN = { mode: "synthetic", n_clients: 20, attacker_ratio: 0.4, dirichlet_alpha: 0.5, attack: "backdoor", rounds: 2 };

const times = {
  read: new Trend("ms_read", true),
  together: new Trend("ms_together", true),
  signin: new Trend("ms_signin", true),
  queue: new Trend("ms_queue", true),
  run: new Trend("ms_run", true),
  event: new Trend("ms_event", true),
};
const wrong = new Rate("wrong_answers");
const busy = new Counter("runs_refused_busy");
const dropped = new Counter("connections_lost");

export const options = {
  discardResponseBodies: false,
  setupTimeout: "60s",
  summaryTrendStats: ["med", "p(95)", "p(99)", "max", "count"],
  scenarios: {
    read: { executor: "constant-vus", vus: READERS, duration: `${SECONDS}s`, exec: "read" },
    live: { executor: "per-vu-iterations", vus: LISTENERS, iterations: 1, maxDuration: `${SECONDS + 20}s`, exec: "live" },
    runs: { executor: "constant-arrival-rate", rate: 1, timeUnit: "5s", duration: `${SECONDS}s`, preAllocatedVUs: 3, exec: "runs" },
    signin: { executor: "constant-arrival-rate", rate: 6, timeUnit: "1m", duration: `${SECONDS}s`, preAllocatedVUs: 2, exec: "signin" },
    together: { executor: "per-vu-iterations", vus: READERS, iterations: 1, startTime: `${SECONDS + 15}s`, maxDuration: "60s", exec: "together" },
  },
  // The aims of the project (docs/ops/PERFORMANCE.md). k6 ends with code 99 when one is missed.
  thresholds: {
    ms_read: ["p(95)<300"],
    ms_event: ["p(95)<1000"],
    wrong_answers: ["rate<0.01"],
    connections_lost: ["count<1"],
  },
};

const json = { "Content-Type": "application/json", Origin: BASE };

function signIn() {
  const body = JSON.stringify({ username: __ENV.K6_USER, password: __ENV.K6_PASSWORD });
  return http.post(`${API}/auth/login`, body, { headers: json });
}

/** One sign-in for all readers: a browser keeps its session, too. */
export function setup() {
  const answer = signIn();
  if (answer.status !== 200) throw new Error(`cannot sign in: ${answer.status} ${answer.body}`);
  const [name, cookies] = Object.entries(answer.cookies).find(([n]) => n.endsWith("delora_session"));
  const headers = { Cookie: `${name}=${cookies[0].value}`, Origin: BASE, "X-CSRF-Token": answer.json("csrf_token") };
  const runs = http.get(`${API}/experiments`, { headers }).json("items");
  const run = runs.find((r) => r.rounds_with_result > 0);
  if (run === undefined) throw new Error("the server has no run to read; start one first");
  const rounds = http.get(`${API}/experiments/${run.id}/rounds`, { headers }).json("items");
  return { headers, run: run.id, round: rounds[rounds.length - 1].round_id };
}

/** What the console asks for on four of its pages. */
function pages({ run, round }) {
  const at = `/experiments/${run}/rounds/${round}`;
  return [
    ["/experiments", `/experiments/${run}/rounds`, at, `${at}/clients`, "/results"],
    ["/experiments", at, `${at}/projection`],
    [`/experiments/${run}/audit?limit=100`, `/runs/${run}/attacks`],
    ["/chain/status", "/policies", "/lab/jobs"],
  ];
}

function open(page, headers, time) {
  const asked = page.map((path) => ["GET", API + path, null, { headers }]);
  for (const answer of http.batch(asked)) {
    time.add(answer.timings.duration);
    wrong.add(answer.status !== 200);
    check(answer, { "a page's question is answered": (r) => r.status === 200 });
  }
}

export function read(data) {
  if (__ITER === 0) sleep(3 * Math.random());
  for (const page of pages(data)) {
    open(page, data.headers, times.read);
    sleep(1 + 2 * Math.random());
  }
}

export function together(data) {
  open(pages(data)[0], data.headers, times.together);
}

/** A page that stands open. How old is an event when it arrives? Server and k6 share one clock here. */
export function live({ headers }) {
  const socket = new WebSocket(`${API.replace(/^http/, "ws")}/ws/events`, null, {
    headers: { Cookie: headers.Cookie, Origin: BASE },
  });
  let ours = false;
  socket.onmessage = (message) => {
    times.event.add(Date.now() - Date.parse(JSON.parse(message.data).ts));
  };
  socket.onclose = () => {
    if (!ours) dropped.add(1);
  };
  setTimeout(() => {
    ours = true;
    socket.close();
  }, SECONDS * 1000);
}

/** Queue a quick run and wait for its end. 409: the one before is still at work, which is a right answer. */
export function runs({ headers }) {
  const body = JSON.stringify({ ...RUN, seed: Math.floor(Math.random() * 1e6) });
  const asked = Date.now();
  const answer = http.post(`${API}/lab/jobs`, body, { headers: { ...headers, ...json } });
  times.queue.add(answer.timings.duration);
  wrong.add(![202, 409].includes(answer.status));
  if (answer.status === 409) busy.add(1);
  if (answer.status !== 202) return;
  const job = `${API}/lab/jobs/${answer.json("id")}`;
  for (let i = 0; i < 120; i++) {
    sleep(0.25);
    const status = http.get(job, { headers }).json("status");
    if (status === "succeeded") {
      times.run.add(Date.now() - asked);
      return;
    }
    if (!["queued", "running"].includes(status)) break;
  }
  wrong.add(true);
}

export function signin() {
  const answer = signIn();
  times.signin.add(answer.timings.duration);
  wrong.add(answer.status !== 200);
  http.post(`${API}/auth/logout`, null, { headers: { Origin: BASE, "X-CSRF-Token": answer.json("csrf_token") } });
}

export function handleSummary({ metrics }) {
  const figures = { readers: READERS, listeners: LISTENERS, seconds: SECONDS, times_ms: {}, aims: {} };
  const lines = [`${READERS} readers and ${LISTENERS} listeners for ${SECONDS} s (milliseconds)`, "", "| | answers | median | 95% within | 99% within | slowest |", "|---|---|---|---|---|---|"];
  for (const name of Object.keys(times)) {
    const v = (metrics[`ms_${name}`] || { values: { count: 0 } }).values;
    if (!v.count) continue;
    const row = [v.med, v["p(95)"], v["p(99)"], v.max].map((x) => Math.round(x));
    figures.times_ms[name] = { count: v.count, median: row[0], p95: row[1], p99: row[2], max: row[3] };
    lines.push(`| ${name} | ${v.count} | ${row.join(" | ")} |`);
  }
  const count = (name) => (metrics[name] ? metrics[name].values.count : 0);
  figures.wrong_answers = { share: metrics.wrong_answers.values.rate, of: metrics.wrong_answers.values.passes + metrics.wrong_answers.values.fails };
  figures.connections_lost = count("connections_lost");
  figures.runs_refused_busy = count("runs_refused_busy");
  figures.requests_per_second = Math.round(metrics.http_reqs.values.rate);
  lines.push("", `wrong answers: ${(100 * figures.wrong_answers.share).toFixed(2)}% of ${figures.wrong_answers.of}; live connections lost: ${figures.connections_lost}; requests a second: ${figures.requests_per_second}`);
  for (const [name, metric] of Object.entries(metrics)) {
    for (const [aim, { ok }] of Object.entries(metric.thresholds || {})) {
      figures.aims[`${name} ${aim}`] = ok;
      lines.push(`${ok ? "met   " : "MISSED"}  ${name} ${aim}`);
    }
  }
  const out = { stdout: lines.join("\n") + "\n" };
  if (__ENV.OUT) out[__ENV.OUT] = JSON.stringify(figures, null, 2) + "\n";
  return out;
}
