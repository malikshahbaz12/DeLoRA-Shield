/**
 * Phase 2 gate: every old link still works. Bookmarks, links in the documents and links that a
 * teammate was sent open the same page and show what they ask for: the run, the round, a client, a
 * filter, a view, a line of the audit log, a version of the policy, a round of a session.
 */
import { expect, test, type Page } from "@playwright/test";

import { API_URL, expectNoAxeViolations, PAGES, PINNED } from "./helpers.js";
import { finishedSession, makeComparison, makeScenario, studioEnabled } from "./studioApi.js";

const heading = (page: Page) => page.locator("main h1");
const select = (page: Page, name: string) => page.getByRole("combobox", { name, exact: true });
const drawer = (page: Page) => page.getByRole("dialog");
/** Rows of a table without its head; long tables render only the rows on screen. */
const rows = (page: Page, name: string) =>
  page.getByRole("grid", { name }).locator("tbody [role=row], tbody tr").filter({ visible: true });

interface Link {
  /** What the link asks for. */
  asks: string;
  url: string;
  title: string;
  /** Where it ends, when that is another address. */
  ends?: RegExp;
  shows?: (page: Page) => Promise<void>;
}

const LINKS: readonly Link[] = [
  ...PAGES.map(([path, title]) => ({
    asks: "a page and a round",
    url: `${path}?${PINNED}`,
    title,
  })),
  { asks: "the user activity", url: "/admin/activity", title: "User activity" },
  { asks: "the state of the system", url: "/admin/system", title: "System" },
  {
    asks: "signing in",
    url: `/login?${PINNED}`,
    title: "Overview",
    ends: /:\d+\/\?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000$/,
  },
  { asks: "the Detection Lab", url: "/lab", title: "Studio", ends: /\/studio\?mode=quick(&|$)/ },
  {
    asks: "a job of the Detection Lab",
    url: "/lab?job=0123456789abcdef",
    title: "Studio",
    ends: /\/studio\?job=0123456789abcdef&mode=quick(&|$)/,
  },
  {
    asks: "the saved scenarios of a quick-run link",
    url: "/studio?mode=sessions",
    title: "Studio",
    shows: async (page) => {
      await expect(page.getByRole("tab", { name: "Sessions" })).toHaveAttribute(
        "aria-selected",
        "true",
      );
    },
  },
  {
    asks: "the flat cluster view with the ground truth",
    url: `/spectral?${PINNED}&view=2d&overlay=truth`,
    title: "Spectral",
    shows: async (page) => {
      await expect(page.getByTestId("scatter-2d")).toBeVisible();
      await expect(page.getByTestId("truth-ring")).toHaveCount(8);
    },
  },
  {
    asks: "one client",
    url: `/clients?${PINNED}&client=client-04`,
    title: "Clients",
    shows: async (page) => {
      await expect(drawer(page).getByRole("heading", { name: "client-04" })).toBeVisible();
    },
  },
  {
    asks: "the clients of one verdict",
    url: `/clients?${PINNED}&verdict=QUARANTINE`,
    title: "Clients",
    shows: async (page) => {
      await expect(select(page, "Verdict")).toHaveText("Quarantined");
      await expect(rows(page, "Clients")).toHaveCount(7);
    },
  },
  {
    asks: "the clients of one stage whose id contains some text",
    url: `/clients?${PINNED}&stage=stage1&q=client-1`,
    title: "Clients",
    shows: async (page) => {
      await expect(select(page, "Stage reached")).toHaveText(/stage ?1|spectral/i);
      await expect(page.getByPlaceholder("client-07")).toHaveValue("client-1");
      await expect(rows(page, "Clients")).toHaveCount(10);
    },
  },
  {
    asks: "the attack monitor without the ground truth",
    url: `/attacks?${PINNED}&truth=hidden`,
    title: "Attack monitor",
    shows: async (page) => {
      await expect(page.getByRole("switch", { name: "Simulation ground truth" })).not.toBeChecked();
    },
  },
  {
    asks: "the audit records of one verdict and one reason",
    url: `/audit?${PINNED}&verdict=QUARANTINE&reason_code=S1:SKEW_PROJECTED_PEER`,
    title: "Audit log",
    shows: async (page) => {
      await expect(select(page, "Verdict")).toHaveText("Quarantined");
      await expect(select(page, "Reason")).toHaveText("Too similar to its peers");
      const records = rows(page, "Audit records");
      await expect(records.first()).toContainText("Quarantined");
      expect(await records.filter({ hasNotText: "Quarantined" }).count()).toBe(0);
    },
  },
  {
    asks: "the audit records of one client, in this round, newest first",
    url: `/audit?${PINNED}&client_id=client-03&scope=round&order=newest`,
    title: "Audit log",
    shows: async (page) => {
      await expect(page.getByPlaceholder("client-07")).toHaveValue("client-03");
      await expect(page.getByRole("switch", { name: "This round only" })).toBeChecked();
      await expect(page.getByRole("switch", { name: "Newest first" })).toBeChecked();
      const clients = rows(page, "Audit records");
      await expect(clients.first()).toContainText("client-03");
      expect(await clients.filter({ hasNotText: "client-03" }).count()).toBe(0);
    },
  },
  {
    asks: "two versions of the policy, side by side",
    url: `/policy?${PINNED}&version=0.2.0&compare=0.3.0`,
    title: "Policy",
    shows: async (page) => {
      await expect(page.getByRole("columnheader", { name: "0.2.0" })).toBeVisible();
      await expect(page.getByRole("columnheader", { name: "0.3.0" })).toBeVisible();
    },
  },
  {
    asks: "the activity of one person",
    url: "/admin/activity?user=nobody&action=login&offset=50",
    title: "User activity",
  },
];

for (const { asks, url, title, ends, shows } of LINKS) {
  test(`a link to ${asks}: ${url.replace(`?${PINNED}`, "?…")}`, async ({ page }) => {
    await page.goto(url, { waitUntil: "networkidle" });
    await expect(heading(page)).toHaveText(title);
    if (ends !== undefined) await expect(page).toHaveURL(ends);
    if (url.includes(PINNED)) await expect(page).toHaveURL(new RegExp(PINNED));
    await shows?.(page);
  });
}

const OF_A_RUN = ["/", "/spectral", "/clients", "/model", "/attacks", "/audit"] as const;

test("a link to a run that is gone says so on every page, and leads to the newest run", async ({
  page,
}) => {
  for (const path of OF_A_RUN) {
    await page.goto(`${path}?exp=removed-long-ago&round=round-000`);
    await expect(page.getByText(/^No run is named “removed-long-ago”\./)).toBeVisible();
    await expect(page.getByText("Reading the round")).toHaveCount(0);
  }
  await expectNoAxeViolations(page);
  await page.getByRole("button", { name: "Show the newest run" }).click();
  await expect(page).not.toHaveURL(/removed-long-ago/);
  await expect(page.getByRole("grid", { name: "Audit records" })).toBeVisible();
});

test("a link to a round that the run does not have leads to its newest round", async ({ page }) => {
  const [run = ""] = PINNED.split("&");
  await page.goto(`/clients?${run}&round=round-900`);
  await expect(page.getByText("This run has no round named “round-900”.")).toBeVisible();
  await page.getByRole("button", { name: "Show its newest round" }).click();
  await expect(page).toHaveURL(new RegExp(PINNED));
  await expect(rows(page, "Clients").first()).toBeVisible();
});

/** Recorded runs without verdicts: one was stopped at once, one measured what no firewall means. */
const UNJUDGED = [
  {
    asks: "was stopped",
    run: "exp=lab--20261217-153319-real-s0&round=round-000",
    round: "This round ended before the firewall judged it. No node had trained.",
    log: "This run ended before the firewall judged it, so there is no audit log.",
    goesOn: async (page: Page) => {
      await page.getByRole("button", { name: "Show the newest run" }).click();
      await expect(page).not.toHaveURL(/20261217-153319/);
      await expect(page.getByRole("grid", { name: "Audit records" })).toBeVisible();
    },
  },
  {
    asks: "no firewall judged",
    run: "exp=m2_vulnerability--fedavg-r0_4&round=round-002",
    round: "No firewall judged this round: all 10 updates were merged, whatever they held.",
    log: "No firewall judged this run, so there is no audit log.",
    goesOn: async (page: Page) => {
      await page.getByRole("link", { name: "See how its model was made" }).click();
      await expect(page).toHaveURL(/\/model\?exp=m2_vulnerability--fedavg-r0_4&round=round-002$/);
      await expect(
        page.getByRole("heading", { name: "All 10 updates were merged without a firewall" }),
      ).toBeVisible();
    },
  },
] as const;

for (const { asks, run, round, log, goesOn } of UNJUDGED)
  test(`a link to a round that ${asks} says so on every page, and leads on`, async ({ page }) => {
    for (const path of ["/", "/spectral", "/clients", "/audit"]) {
      await page.goto(`${path}?${run}`);
      await expect(page.getByText(path === "/audit" ? log : round)).toBeVisible();
      await expect(page.getByRole("button", { name: "Retry" })).toHaveCount(0);
    }
    await expectNoAxeViolations(page);
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
    await goesOn(page);
  });

test("a link to one line of the audit log, and to a later page of it", async ({
  page,
  request,
}) => {
  const [exp = ""] = PINNED.replace("exp=", "").split("&");
  const log = async (query: string) =>
    (await (await request.get(`${API_URL}/api/v1/experiments/${exp}/audit?${query}`)).json()) as {
      audit_log: string;
      next_cursor: number;
      items: { line: number }[];
    };
  const { audit_log, next_cursor, items } = await log("limit=5");
  const at = items[2]?.line ?? 0; // the address counts from 0, people from 1
  await page.goto(`/audit?${PINNED}&line=${String(at)}`, { waitUntil: "networkidle" });
  await expect(drawer(page)).toContainText(`${audit_log}:${String(at + 1)}`);
  await page.goto(`/audit?${PINNED}&cursor=${String(next_cursor)}`, { waitUntil: "networkidle" });
  await expect(page.getByText(`records from line ${String(next_cursor + 1)}`)).toBeVisible();
});

test("links to a scenario, a comparison and a round of a session", async ({ page, request }) => {
  test.skip(!(await studioEnabled(request)), "the Studio is disabled (DELORA_LAB_ENABLED unset)");
  test.setTimeout(150_000);
  const session = await finishedSession(request, "Linked session", 3);
  await page.goto(`/studio/sessions/${session.id}?view=1&tab=timeline`, {
    waitUntil: "networkidle",
  });
  await expect(heading(page)).toHaveText("Linked session");
  await expect(page.getByText(/^round-001, left of the wall/)).toBeVisible();
  await expect(page.getByRole("tab", { name: "Timeline" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  // The run of a session has the same link as every other run.
  await page.goto(`/clients?exp=${session.exp}&round=round-001`, { waitUntil: "networkidle" });
  await expect(rows(page, "Clients")).toHaveCount(20);

  const scenario = await makeScenario(request, "Linked scenario", 1);
  await page.goto(`/studio/scenarios/${scenario}`, { waitUntil: "networkidle" });
  await expect(heading(page)).toHaveText("Linked scenario");
  await page.goto(`/studio/comparisons/${await makeComparison(request, scenario)}`, {
    waitUntil: "networkidle",
  });
  await expect(heading(page)).toContainText("Linked scenario");
});
