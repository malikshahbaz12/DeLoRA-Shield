/**
 * I-33: the console's Content-Security-Policy blocks injected inline scripts. The policy comes
 * from config/csp.ts (a header from `vite preview`, and a meta tag in the built index.html).
 */
import { expect, test, type Page } from "@playwright/test";

import { PINNED } from "./helpers.js";

/** The app has rendered: the console shell, or the sign-in page in server mode. */
async function rendered(page: Page) {
  await page.waitForFunction(() => (document.getElementById("root")?.childElementCount ?? 0) > 0);
}

test("the console sends a CSP and security headers", async ({ page }) => {
  const response = await page.goto(`/?${PINNED}`);
  const headers = response?.headers() ?? {};
  const csp = headers["content-security-policy"] ?? "";
  const scriptSrc = csp.split(";").find((d) => d.trim().startsWith("script-src")) ?? "";
  expect(scriptSrc.trim()).toBe("script-src 'self'");
  expect(csp).toContain("frame-ancestors 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-frame-options"]).toBe("DENY");
});

test("an injected inline script is blocked", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  await rendered(page);
  const result = await page.evaluate(async () => {
    const violation = new Promise<string>((resolve) => {
      document.addEventListener(
        "securitypolicyviolation",
        (e) => {
          resolve(e.effectiveDirective);
        },
        { once: true },
      );
    });
    const script = document.createElement("script");
    script.textContent = "window.__deloraInjected = true;";
    document.body.appendChild(script);
    const directive = await violation;
    return {
      directive,
      ran: (window as unknown as { __deloraInjected?: boolean }).__deloraInjected === true,
    };
  });
  expect(result.ran).toBe(false);
  expect(result.directive).toBe("script-src-elem");
});

test("an inline event handler is blocked too", async ({ page }) => {
  await page.goto(`/?${PINNED}`);
  await rendered(page);
  const ran = await page.evaluate(async () => {
    const img = document.createElement("img");
    img.setAttribute("onerror", "window.__deloraHandler = true");
    img.src = "data:,not-an-image";
    document.body.appendChild(img);
    await new Promise((r) => setTimeout(r, 200));
    return (window as unknown as { __deloraHandler?: boolean }).__deloraHandler === true;
  });
  expect(ran).toBe(false);
});
