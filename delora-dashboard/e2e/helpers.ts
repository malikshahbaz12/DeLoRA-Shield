import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const API_URL = process.env.VITE_API_URL ?? "http://127.0.0.1:8000";
/** A finished, recorded run: its numbers never change, so flows and visuals are stable. */
export const PINNED = "exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000";

export const PAGES = [
  ["/", "Overview"],
  ["/spectral", "Spectral"],
  ["/clients", "Clients"],
  ["/lab", "Detection Lab"],
  ["/benchmarks", "Benchmarks"],
  ["/audit", "Audit log"],
  ["/policy", "Policy"],
  ["/chain", "Chain and ledger"],
  ["/settings", "Settings"],
] as const;

export async function setTheme(page: Page, theme: "light" | "dark") {
  await page.addInitScript((t) => {
    try {
      window.localStorage.setItem("delora.theme", t);
    } catch {
      /* storage blocked */
    }
  }, theme);
}

/**
 * The Settings design reference fetches a missing round on purpose, to show a real 404 error
 * state; that one failed request is expected.
 */
const EXPECTED_FAILURES = [/\/rounds\/round-does-not-exist$/];

/** Console errors, exceptions and failed API responses (other than the expected ones). */
export function collectErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => {
    // Failed requests are reported below with their URL instead.
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource"))
      errors.push(m.text());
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
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const summary = result.violations.map(
    (v) =>
      `${v.id} (${v.impact ?? "?"}): ${v.nodes
        .map((n) => n.target.join(" "))
        .slice(0, 3)
        .join(", ")}`,
  );
  expect(summary).toEqual([]);
}
