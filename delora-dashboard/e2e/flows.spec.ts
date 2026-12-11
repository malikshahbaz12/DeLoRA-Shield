/** User flows against the real API and the production build. Numbers are compared with the API. */
import { expect, test } from "@playwright/test";

import { API_URL, collectErrors, PINNED } from "./helpers.js";

const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";

test("Overview tiles match the API and open the filtered client list", async ({
  page,
  request,
}) => {
  const round = (await (
    await request.get(`${API_URL}/api/v1/experiments/${EXP}/rounds/round-000`)
  ).json()) as {
    result: { n_clients: number; verdict_counts: Record<string, number> };
  };
  await page.goto(`/?${PINNED}`);
  const quarantined = page.getByRole("button", { name: /^Quarantined/ });
  await expect(quarantined).toContainText(String(round.result.verdict_counts.QUARANTINE));
  await expect(page.getByRole("button", { name: /^Clients/ })).toContainText(
    String(round.result.n_clients),
  );
  await quarantined.click();
  await expect(page).toHaveURL(/\/clients\?.*verdict=QUARANTINE/);
  const rows = page.getByRole("grid", { name: "Clients" }).getByRole("row");
  await expect(rows).toHaveCount((round.result.verdict_counts.QUARANTINE ?? 0) + 1);
});

test("Spectral renders the 3D view with WebGL and selecting a client opens the drawer", async ({
  page,
}) => {
  const errors = collectErrors(page);
  await page.goto(`/spectral?${PINNED}`);
  const canvas = page.getByTestId("cluster-3d");
  await expect(canvas.locator("canvas")).toBeVisible();
  await canvas.focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("+");
  await page.getByRole("button", { name: "2D" }).click();
  await expect(page).toHaveURL(/view=2d/);
  const point = page.getByTestId("scatter-2d").locator("[data-verdict]").first();
  await point.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page).toHaveURL(/client=client-/);
  expect(errors).toEqual([]);
});

test("Detection Lab runs a synthetic job end to end, or explains how to enable it", async ({
  page,
  request,
}) => {
  const jobs = await request.get(`${API_URL}/api/v1/lab/jobs`);
  await page.goto("/lab");
  if (jobs.status() === 403) {
    await expect(page.getByText("The Detection Lab is disabled")).toBeVisible();
    await expect(page.getByText("DELORA_LAB_ENABLED=1 make api")).toBeVisible();
    return;
  }
  test.skip(
    ((await jobs.json()) as { running: string | null }).running !== null,
    "another lab run is in progress",
  );
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("Finished", { timeout: 60_000 });
  await page.getByRole("link", { name: "Open in Overview" }).click();
  await expect(page.getByText("Synthetic lab run")).toBeVisible();
});

test("Audit log pages forward and back", async ({ page }) => {
  await page.goto(`/audit?${PINNED}`);
  const status = page.getByText(/records from line/);
  await expect(status).toContainText("from line 0");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page).toHaveURL(/cursor=\d+/);
  await expect(status).not.toContainText("from line 0 ");
  await page.getByRole("button", { name: "Previous", exact: true }).click();
  await expect(page).not.toHaveURL(/cursor=/);
});

test("the theme toggle switches every token and is remembered", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  const html = page.locator("html");
  const before = await html.getAttribute("data-theme");
  await page.getByRole("button", { name: /theme/i }).click();
  await expect(html).not.toHaveAttribute("data-theme", before ?? "");
  await page.reload();
  await expect(html).not.toHaveAttribute("data-theme", before ?? "");
});
