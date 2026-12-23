/**
 * Performance budgets (I-24), measured on the production build with the real API.
 * Results are also written to perf-results/perf.json for docs/ui/PERFORMANCE.md.
 *   - first-route JS (everything "/" loads), gzip: under 300 kB
 *   - Overview: stat tiles show live numbers within 1 s of navigation start
 *   - 3D cluster view at 60 clients: frame time while orbiting (reported; headless Chromium uses
 *     software WebGL, so this is a pessimistic number)
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";

import { expect, test } from "@playwright/test";

import { API_URL, PINNED } from "./helpers.js";

const OUT = "perf-results/perf.json";
function record(key: string, value: unknown) {
  mkdirSync("perf-results", { recursive: true });
  let data: Record<string, unknown> = {};
  try {
    data = JSON.parse(readFileSync(OUT, "utf-8")) as Record<string, unknown>;
  } catch {
    /* first entry */
  }
  data[key] = value;
  data.measured_at_utc = new Date().toISOString();
  writeFileSync(OUT, JSON.stringify(data, null, 2) + "\n");
}

test.describe.configure({ mode: "serial" });

test("first-route JavaScript is under 300 kB gzip", async ({ page }) => {
  const bodies: Promise<Buffer>[] = [];
  page.on("response", (r) => {
    if (r.url().endsWith(".js") && r.url().startsWith("http://127.0.0.1:4173"))
      bodies.push(r.body());
  });
  await page.goto(`/?${PINNED}`, { waitUntil: "networkidle" });
  const buffers = await Promise.all(bodies);
  const gzip = buffers.reduce((n, b) => n + gzipSync(b, { level: 9 }).length, 0);
  record("first_route_js", {
    files: buffers.length,
    raw_bytes: buffers.reduce((n, b) => n + b.length, 0),
    gzip_bytes: gzip,
  });
  expect(gzip).toBeLessThan(300 * 1024);
});

test("Overview shows live numbers within 1 s", async ({ page }) => {
  const samples: number[] = [];
  for (let i = 0; i < 5; i++) {
    await page.goto(`/?${PINNED}`);
    await expect(page.getByRole("button", { name: /^Clients\s*\d/ })).toBeVisible();
    samples.push(await page.evaluate(() => performance.now()));
  }
  const sorted = [...samples].sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)] ?? Infinity;
  record("overview_first_load_ms", { samples, median });
  expect(median).toBeLessThan(1000);
});

test("3D cluster view frame time at 60 clients", async ({ page, request }) => {
  const exps = (await (await request.get(`${API_URL}/api/v1/experiments`)).json()) as {
    items: { id: string }[];
  };
  const exp = exps.items.find((e) => e.id.startsWith("e5_scaling--none-n60"))?.id;
  test.skip(exp === undefined, "needs the 60-client E-5 round (make scaling)");
  await page.goto(`/spectral?exp=${exp ?? ""}&round=round-000`);
  const view = page.getByTestId("cluster-3d");
  await expect(view.locator("canvas")).toBeVisible();
  // The plot's own caption: the run picker and the page header name the number of clients too.
  await expect(page.getByText(/^The first three components/)).toContainText("60 clients");
  await view.focus();
  const frames = await page.evaluate(async () => {
    const el = document.querySelector('[data-testid="cluster-3d"]');
    if (!el) return [];
    const out: number[] = [];
    let last = performance.now();
    for (let i = 0; i < 120; i++) {
      el.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
      await new Promise<void>((r) =>
        requestAnimationFrame(() => {
          r();
        }),
      );
      const now = performance.now();
      out.push(now - last);
      last = now;
    }
    return out;
  });
  const sorted = [...frames].sort((a, b) => a - b);
  const p = (q: number) =>
    sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? NaN;
  record("cluster3d_60_clients", {
    experiment: exp,
    frames: frames.length,
    median_ms: p(0.5),
    p95_ms: p(0.95),
    renderer: await page.evaluate(() => {
      const gl = document.createElement("canvas").getContext("webgl");
      const ext = gl?.getExtension("WEBGL_debug_renderer_info");
      return ext && gl ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "unknown";
    }),
  });
  expect(frames.length).toBe(120);
});
