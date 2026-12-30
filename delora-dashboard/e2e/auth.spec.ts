/**
 * I-33 in server mode: sign in, see the role, open the Admin pages, sign out. Runs only against a
 * server-mode API on the console's origin:
 *
 *   DATABASE_URL=... DELORA_MODE=server DELORA_SECRET_KEY=... DELORA_COOKIE_SECURE=0 \
 *     DELORA_API_PORT=8013 python -m delora_api          # with an Admin from delora-admin
 *   VITE_API_URL=/ DELORA_PROXY_API=http://127.0.0.1:8013 \
 *   E2E_ADMIN_USER=admin E2E_ADMIN_PASSWORD=... npx playwright test auth.spec.ts --project=chromium
 *
 * E2E_SECOND_FACTOR=1 when that server asks Admins for a second factor (DELORA_REQUIRE_SECOND_FACTOR=admin,
 * as every new server does). The test then sets one up for a new Admin, so it runs once per account.
 *
 * (DELORA_COOKIE_SECURE=0 only because the preview is plain HTTP on loopback.)
 */
import { createHmac } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { collectErrors, expectNoAxeViolations } from "./helpers.js";

const USER = process.env.E2E_ADMIN_USER ?? "";
const PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";
const ASKED = process.env.E2E_SECOND_FACTOR === "1";

test.skip(
  process.env.DELORA_PROXY_API === undefined || PASSWORD === "",
  "needs a server-mode API (DELORA_PROXY_API) and E2E_ADMIN_USER / E2E_ADMIN_PASSWORD",
);

/** What an authenticator app shows now for this key (RFC 6238: SHA-1, 6 digits, 30 seconds). */
function codeOf(secret: string): string {
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = Array.from(secret.replace(/\s/g, ""), (c) =>
    letters.indexOf(c).toString(2).padStart(5, "0"),
  ).join("");
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((b) => parseInt(b, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const mac = createHmac("sha1", key).update(step).digest();
  const at = mac.readUInt8(mac.length - 1) & 15;
  return String((mac.readUInt32BE(at) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** The first sign-in of an Admin: nothing opens before the second factor is on. */
async function setUpSecondFactor(page: Page): Promise<string> {
  const setUp = page.getByRole("button", { name: "Set up second factor" });
  await expect(setUp).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
  expect((await page.request.get("/api/v1/experiments")).status()).toBe(403);
  await expectNoAxeViolations(page);

  await setUp.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Current password").fill(PASSWORD);
  await dialog.getByRole("button", { name: "Continue" }).click();
  const secret = await dialog.locator("code").innerText();
  await dialog.getByLabel("Code").fill(codeOf(secret));
  await dialog.getByRole("button", { name: "Turn on" }).click();
  const codes = dialog.getByRole("list", { name: "Recovery codes" }).getByRole("listitem");
  await expect(codes).toHaveCount(10);
  await expectNoAxeViolations(page);
  const recovery = await codes.first().innerText();
  await dialog.getByRole("button", { name: "I have kept them" }).click();
  return recovery;
}

test("sign in, use the admin pages, sign out", async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto("/");
  const form = page.getByRole("form", { name: "Sign in" });
  await expect(form).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
  await expectNoAxeViolations(page);

  await form.getByLabel("Username").fill(USER);
  await form.getByLabel("Password").fill("definitely-not-it");
  await form.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong username or password.");

  await form.getByLabel("Password").fill(PASSWORD);
  await form.getByRole("button", { name: "Sign in" }).click();
  const recovery = ASKED ? await setUpSecondFactor(page) : "";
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

  if (ASKED) {
    // From now on the password alone is not enough; a recovery code stands in for a lost phone.
    await form.getByLabel("Username").fill(USER);
    await form.getByLabel("Password").fill(PASSWORD);
    await form.getByRole("button", { name: "Sign in" }).click();
    await form.getByLabel("Code").fill(recovery);
    await expect(nav).toHaveCount(0);
    await form.getByRole("button", { name: "Sign in" }).click();
    await expect(nav).toBeVisible();
  }
  // A refused sign-in logs a 401 in the browser console; nothing else may.
  expect(errors.filter((e) => !e.includes("401"))).toEqual([]);
});
