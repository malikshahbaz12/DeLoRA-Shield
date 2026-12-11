/**
 * Capture every page in light and dark themes from a running dashboard (default the dev server
 * on :5173 against the real API) into docs/ui/screenshots/. Screenshots are of real data only.
 *
 * Usage: npm run screenshots -- [--base http://127.0.0.1:5173] [--only overview,spectral] [--query "exp=...&round=..."]
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

import { chromium } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../../docs/ui/screenshots");

const PAGES = [
  ["overview", "/"],
  ["spectral", "/spectral"],
  ["clients", "/clients"],
  ["lab", "/lab"],
  ["benchmarks", "/benchmarks"],
  ["audit", "/audit"],
  ["policy", "/policy"],
  ["chain", "/chain"],
  ["settings", "/settings"],
] as const;

const { values } = parseArgs({
  options: {
    base: { type: "string", default: "http://127.0.0.1:5173" },
    only: { type: "string" },
    query: { type: "string", default: "" },
    full: { type: "boolean", default: false },
    suffix: { type: "string", default: "" },
  },
});

async function main() {
  await mkdir(outDir, { recursive: true });
  const only = values.only?.split(",");
  const browser = await chromium.launch();
  for (const theme of ["light", "dark"] as const) {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 1,
    });
    await context.addInitScript((t) => {
      try {
        window.localStorage.setItem("delora.theme", t);
      } catch {
        /* ignore */
      }
    }, theme);
    const page = await context.newPage();
    for (const [name, route] of PAGES) {
      if (only && !only.includes(name)) continue;
      const q = values.query === "" ? "" : `?${values.query}`;
      await page.goto(`${values.base}${route}${q}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(800);
      const file = path.join(outDir, `${name}${values.suffix}-${theme}.png`);
      await page.screenshot({ path: file, fullPage: values.full });
      console.log(file);
    }
    await context.close();
  }
  await browser.close();
}

main().catch((error: unknown) => {
  console.error(error);
  process.exit(1);
});
