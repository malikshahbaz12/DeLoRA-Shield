import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const API_URL = process.env.VITE_API_URL ?? "http://127.0.0.1:8000";
/** A finished, recorded run: its numbers never change, so flows and visuals are stable. */
export const PINNED = "exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000";

export const PAGES = [
  ["/", "Overview"],
  ["/spectral", "Spectral"],
  ["/clients", "Clients"],
  ["/attacks", "Attack monitor"],
  ["/model", "Model"],
  ["/studio", "Studio"],
  ["/live", "Live nodes"],
  ["/benchmarks", "Benchmarks"],
  ["/audit", "Audit log"],
  ["/policy", "Policy"],
  ["/chain", "Chain and ledger"],
  ["/settings", "Settings"],
] as const;

/**
 * The Settings design reference fetches a missing round on purpose, to show a real 404 error
 * state; that one failed request is expected.
 */
const EXPECTED_FAILURES = [
  /\/rounds\/round-does-not-exist$/,
  // Live runs are off by default; the page then says how to switch them on.
  /\/api\/v1\/live\/runs$/,
];

/**
 * What libraries write into the browser's log by themselves, with the version that does it
 * (docs/ui/PERFORMANCE.md). `routes.spec.ts` fails when the version changes: look then whether the
 * message is still there.
 */
export const KNOWN_WARNINGS = [
  { library: "@react-three/fiber", version: "8.18.0", text: /^THREE\.Clock: This module has been/ },
  // The 3D view closes and gives its graphics memory back.
  { library: "three", version: "0.187.0", text: /^THREE\.WebGLRenderer: Context Lost\.$/ },
  // The graphics driver of the browser under test, when it takes the picture of a 3D drawing.
  { library: null, version: null, text: /GL Driver Message \(OpenGL, Performance/ },
] as const;

/** Every message in the console, exceptions and failed API responses (other than the expected). */
export function collectErrors(page: Page): string[] {
  const errors: string[] = [];
  // Whatever the page's security rule stops, also where a library swallows the error: Chromium says
  // nothing about it then.
  void page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      console.error(`stopped by the security rule: ${e.effectiveDirective} ${e.blockedURI}`);
    });
  });
  page.on("console", (m) => {
    // Failed requests are reported below with their URL instead.
    if (m.text().startsWith("Failed to load resource")) return;
    if (KNOWN_WARNINGS.some((w) => w.text.test(m.text()))) return;
    errors.push(m.type() === "error" ? m.text() : `${m.type()}: ${m.text()}`);
  });
  page.on("response", (r) => {
    if (r.status() >= 400 && !EXPECTED_FAILURES.some((re) => re.test(r.url()))) {
      errors.push(`${String(r.status())} ${r.url()}`);
    }
  });
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

/** WCAG 2.2 A/AA rules; any violation fails with the rule ids and targets. */
export async function expectNoAxeViolations(page: Page) {
  // Something that arrives fades in for 140 ms (a new round may come at any time): colours are
  // measured at rest, not on the way.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished),
    ).then(() => undefined),
  );
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const summary = result.violations.map(
    (v) =>
      `${v.id} (${v.impact ?? "?"}): ${v.nodes
        .map((n) => `${n.target.join(" ")} [${n.any[0]?.message ?? ""}] ${n.html.slice(0, 160)}`)
        .slice(0, 3)
        .join(", ")}`,
  );
  await page.emulateMedia({ reducedMotion: null });
  expect(summary).toEqual([]);
}
