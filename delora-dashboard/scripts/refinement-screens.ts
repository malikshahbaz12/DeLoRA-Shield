/**
 * Every page of the console at 1440x900 and 1920x1080, for the side-by-side review of the
 * refinement (docs/refinement/before/, later after/).
 *
 *   npm run refinement-screens -- --out before [--base http://127.0.0.1:4173]
 *                                 [--api http://127.0.0.1:8000] [--only overview,clients]
 *
 * Needs the API with DELORA_LAB_ENABLED=1 and a worker: it builds one small Studio scenario, runs
 * a session and a comparison, and photographs those pages too. Use a scratch DATABASE_URL and a
 * copy of runs/. With E2E_ADMIN_USER and E2E_ADMIN_PASSWORD (server mode, see e2e/auth.spec.ts) it
 * photographs only the sign-in page and the Users page. This computer's name is covered.
 */
import { mkdir } from "node:fs/promises";
import { hostname } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

import { chromium, type Page } from "@playwright/test";

const { values } = parseArgs({
  options: {
    out: { type: "string" },
    base: { type: "string", default: "http://127.0.0.1:4173" },
    api: { type: "string", default: "http://127.0.0.1:8000" },
    only: { type: "string" },
  },
});
if (values.out === undefined || !/^[\w-]+$/.test(values.out)) {
  throw new Error("--out names the folder in docs/refinement/, e.g. --out before");
}
const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../../docs/refinement", values.out);
const only = values.only?.split(",");
const RUN = "exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000";
const SIZES = [
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
];
const user = process.env.E2E_ADMIN_USER;
const password = process.env.E2E_ADMIN_PASSWORD;

type Shot = readonly [name: string, url: string, prepare?: (page: Page) => Promise<void>];

const PAGES: Shot[] = [
  ["overview", `/?${RUN}`],
  ["spectral-3d", `/spectral?${RUN}`],
  ["spectral-2d", `/spectral?${RUN}&view=2d`],
  ["clients", `/clients?${RUN}`],
  ["clients-drawer", `/clients?${RUN}&client=client-04`],
  ["attack-monitor", `/attacks?${RUN}`],
  ["studio", `/studio?${RUN}`],
  ["studio-quick-run", `/studio?${RUN}&mode=quick`],
  ["benchmarks", `/benchmarks?${RUN}`],
  ["audit-log", `/audit?${RUN}`],
  ["policy", `/policy?${RUN}&version=0.3.0&compare=0.2.0`],
  ["chain-and-ledger", `/chain?${RUN}`],
  ["settings", `/settings?${RUN}`],
  ["user-activity", `/admin/activity?${RUN}`],
  ["system", `/admin/system?${RUN}`],
  ["not-found", `/no-such-page?${RUN}`],
  ["command-palette", `/?${RUN}`, (page) => page.keyboard.press("Control+k")],
  ["shortcuts-help", `/?${RUN}`, (page) => page.keyboard.press("?")],
];

async function call(method: string, route: string, body?: unknown) {
  const r = await fetch(`${values.api}/api/v1/studio${route}`, {
    method,
    headers: { "content-type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!r.ok) throw new Error(`${method} ${route}: ${String(r.status)} ${await r.text()}`);
  return (await r.json()) as { id: string; status: string };
}

async function finished(route: string) {
  for (let i = 0; i < 600; i++) {
    const { status } = await call("GET", route);
    if (status === "finished") return;
    if (status === "failed") throw new Error(`${route} failed`);
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`${route} did not finish`);
}

/** A 12-node network with a ring of 5 that joins in round 1, run to its end and compared. */
async function studioPages(): Promise<Shot[]> {
  const scenario = await call("POST", "/scenarios", {
    name: "Late-joining ring",
    mode: "synthetic",
    seed: 7,
    rounds: 4,
  });
  const nodes = `/scenarios/${scenario.id}/nodes/bulk`;
  await call("POST", nodes, { count: 12, id_prefix: "node" });
  await call("POST", nodes, {
    count: 5,
    id_prefix: "ring",
    designated_role: "malicious",
    join_round: 1,
    profile: { attack: "backdoor", ring_id: "ring-a" },
  });
  const session = await call("POST", "/sessions", { scenario_id: scenario.id });
  await call("POST", `/sessions/${session.id}/resume`);
  await finished(`/sessions/${session.id}`);
  const comparison = await call("POST", "/comparisons", { scenario_id: scenario.id });
  await finished(`/comparisons/${comparison.id}`);
  return [
    ["studio-builder", `/studio/scenarios/${scenario.id}`],
    ["studio-session", `/studio/sessions/${session.id}`],
    ["studio-comparison", `/studio/comparisons/${comparison.id}`],
  ];
}

async function main() {
  await mkdir(outDir, { recursive: true });
  const browser = await chromium.launch();
  const page = await (await browser.newContext()).newPage();
  const shoot = async ([name, url, prepare]: Shot) => {
    if (only && !only.includes(name)) return;
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await page.goto(`${values.base}${url}`, { waitUntil: "networkidle" });
      await prepare?.(page);
      await page.waitForTimeout(1000);
      const file = `${name}-${String(size.width)}x${String(size.height)}.png`;
      await page.screenshot({
        path: path.join(outDir, file),
        animations: "disabled",
        mask: [page.getByText(hostname())],
        maskColor: "#afbac9",
      });
      console.log(file);
    }
  };
  if (user !== undefined && password !== undefined) {
    await shoot(["sign-in", "/"]);
    await page.goto(values.base);
    await page.getByLabel("Username").fill(user);
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("navigation", { name: "Main" }).waitFor();
    await shoot(["users", "/admin/users"]);
  } else {
    for (const shot of [...PAGES, ...(await studioPages())]) await shoot(shot);
  }
  await browser.close();
}

main().catch((error: unknown) => {
  console.error(error);
  process.exit(1);
});
