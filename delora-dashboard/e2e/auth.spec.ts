/**
 * I-33 in server mode: sign in, see the role, open the Admin pages, sign out. Runs only against a
 * server-mode API on the console's origin:
 *
 *   DATABASE_URL=... DELORA_MODE=server DELORA_SECRET_KEY=... DELORA_COOKIE_SECURE=0 \
 *     DELORA_API_PORT=8013 python -m delora_api          # with an Admin from delora-admin
 *   VITE_API_URL=/ DELORA_PROXY_API=http://127.0.0.1:8013 \
 *   E2E_ADMIN_USER=admin E2E_ADMIN_PASSWORD=... npx playwright test auth.spec.ts
 *
 * (DELORA_COOKIE_SECURE=0 only because the preview is plain HTTP on loopback.)
 */
import { expect, test } from "@playwright/test";

import { collectErrors } from "./helpers.js";

const USER = process.env.E2E_ADMIN_USER ?? "";
const PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(
  process.env.DELORA_PROXY_API === undefined || PASSWORD === "",
  "needs a server-mode API (DELORA_PROXY_API) and E2E_ADMIN_USER / E2E_ADMIN_PASSWORD",
);

test("sign in, use the admin pages, sign out", async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto("/");
  const form = page.getByRole("form", { name: "Sign in" });
  await expect(form).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);

  await form.getByLabel("Username").fill(USER);
  await form.getByLabel("Password").fill("definitely-not-it");
  await form.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong username or password.");

  await form.getByLabel("Password").fill(PASSWORD);
  await form.getByRole("button", { name: "Sign in" }).click();
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav).toBeVisible();
  await expect(page.getByRole("button", { name: new RegExp(`${USER}.*Admin`) })).toBeVisible();
  await expect(page.getByTestId("local-mode")).toHaveCount(0);

  const cookies = await page.context().cookies();
  const session = cookies.find((c) => c.name.endsWith("delora_session"));
  expect(session?.httpOnly).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  expect(await page.evaluate(() => document.cookie)).not.toContain("delora_session");

  await nav.getByRole("link", { name: "Users" }).click();
  await expect(page.getByRole("grid", { name: "Users" })).toContainText(USER);
  await nav.getByRole("link", { name: "User activity" }).click();
  const actions = page.getByRole("grid", { name: "User actions" });
  await expect(actions).toContainText("auth.login_failed");
  await expect(actions).toContainText("auth.login");

  await page.getByRole("button", { name: new RegExp(USER) }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
  const after = await page.request.get("/api/v1/experiments");
  expect(after.status()).toBe(401);
  // The failed sign-in logs one 401 in the browser console; nothing else may.
  expect(errors.filter((e) => !e.includes("401"))).toEqual([]);
});
