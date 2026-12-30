/**
 * High contrast (Q-15): a reader who gives the browser a contrast theme of the system reads the
 * same page in the system's colours. Whatever is drawn in ordinary colours is still there, and what
 * is chosen can still be told from what is not. Each page is compared with itself.
 */
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations, PINNED } from "./helpers.js";

declare global {
  interface Window {
    drawn: { el: Element; part: "background-color" | "fill" | "stroke"; least: number }[];
  }
}

/** Runs in the page: contrast of a colour against the ground behind it. */
async function tools(page: Page) {
  await page.addInitScript(() => {
    const read = (c: string) => {
      const n = (c.match(/[\d.]+/g) ?? []).map(Number);
      return { rgb: n.slice(0, 3), alpha: c === "none" ? 0 : (n[3] ?? 1) };
    };
    const light = (rgb: number[]) => {
      const [r = 0, g = 0, b = 0] = rgb.map((v) => {
        const c = v / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const ratio = (a: number[], b: number[]) => {
      const [x, y] = [light(a), light(b)];
      return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
    };
    const groundOf = (el: Element) => {
      for (let p = el.parentElement; p !== null; p = p.parentElement) {
        const c = read(getComputedStyle(p).backgroundColor);
        if (c.alpha === 1) return c.rgb;
      }
      return [255, 255, 255];
    };
    /** From 1 to 21, or null when nothing is painted. */
    Object.assign(window, {
      contrastOf: (el: Element, part: string) => {
        const c = read(getComputedStyle(el).getPropertyValue(part));
        return c.alpha < 0.9 ? null : ratio(c.rgb, groundOf(el));
      },
      wordsOf: (el: Element) => {
        const style = getComputedStyle(el);
        const own = read(style.backgroundColor);
        const plate = read(getComputedStyle(document.body.parentElement ?? el).backgroundColor);
        const kept = style.getPropertyValue("forced-color-adjust") === "none";
        const ground = kept ? (own.alpha === 1 ? own.rgb : groundOf(el)) : plate.rgb;
        return ratio(read(style.color).rgb, ground);
      },
    });
  });
}

/** Notes what is drawn on the page and can be seen: marks, bars and lines (3 to 1), words (4.5). */
const note = (page: Page) =>
  page.evaluate(() => {
    const { contrastOf } = window as unknown as {
      contrastOf: (el: Element, part: string) => number | null;
    };
    window.drawn = [];
    for (const el of Array.from(document.querySelectorAll("body *"))) {
      const r = el.getBoundingClientRect();
      const svg = el instanceof SVGElement && el.tagName !== "svg";
      if ((r.width < 1 && r.height < 1) || !el.checkVisibility({ opacityProperty: true })) continue;
      if (svg) {
        if (el.closest("defs, mask, clipPath") !== null) continue;
        const words = el.tagName === "text" || el.tagName === "tspan";
        const shape = ["rect", "circle", "ellipse", "path", "polygon"].includes(el.tagName);
        const lines = ["line", "polyline"].includes(el.tagName);
        const parts = [
          ...(words || shape ? (["fill"] as const) : []),
          ...(shape || lines ? (["stroke"] as const) : []),
        ];
        for (const part of parts)
          if ((contrastOf(el, part) ?? 0) >= 3)
            window.drawn.push({ el, part, least: words ? 4.5 : 3 });
      } else if (
        el.textContent.trim() === "" &&
        !el.matches("button, input, canvas") &&
        (contrastOf(el, "background-color") ?? 0) >= 3
      )
        window.drawn.push({ el, part: "background-color", least: 3 });
    }
    return window.drawn.length;
  });

/** What was noted and can no longer be seen. */
const lost = (page: Page) =>
  page.evaluate(() => {
    const { contrastOf, wordsOf } = window as unknown as {
      contrastOf: (el: Element, part: string) => number | null;
      wordsOf: (el: Element) => number;
    };
    const out = new Set<string>();
    for (const { el, part, least } of window.drawn) {
      if (!el.isConnected) continue;
      const now = contrastOf(el, part) ?? 1;
      if (now >= least) continue;
      const name = el.textContent.trim().slice(0, 30);
      const cls = (el.getAttribute("class") ?? "").slice(0, 60);
      out.add(`${el.tagName} "${name}" ${part} ${now.toFixed(1)} (${cls})`);
    }
    // Words of the page: on a plate in the ground's colour that the browser lays under them, or on
    // the element's own ground where the page keeps its colours.
    for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
      if (el instanceof SVGElement || el.closest(".sr-only, option, noscript") !== null) continue;
      const own = Array.from(el.childNodes).some(
        (n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim() !== "",
      );
      if (!own || !el.checkVisibility({ opacityProperty: true })) continue;
      const value = wordsOf(el);
      if (value < 4.5)
        out.add(`the words "${el.textContent.trim().slice(0, 30)}" ${value.toFixed(1)}`);
    }
    return [...out];
  });

const PLACES = [
  ["Overview", `/?${PINNED}`],
  ["Spectral", `/spectral?${PINNED}&view=2d`],
  ["Attack monitor", `/attacks?${PINNED}`],
  ["a client", `/clients?${PINNED}&client=client-04`],
  ["Benchmarks", `/benchmarks?${PINNED}`],
  ["Policy", `/policy?${PINNED}`],
  ["Model", `/model?${PINNED}`],
  ["Chain", `/chain?${PINNED}`],
  ["Studio", `/studio?${PINNED}`],
  ["Quick run", `/studio?${PINNED}&mode=quick`],
] as const;

for (const scheme of ["dark", "light"] as const) {
  for (const [name, url] of PLACES) {
    test(`${name}: nothing drawn is lost in a ${scheme} contrast theme`, async ({ page }) => {
      await tools(page);
      await page.setViewportSize({ width: 1280, height: 1400 });
      await page.goto(url, { waitUntil: "networkidle" });
      expect(await note(page)).toBeGreaterThan(5);
      await page.emulateMedia({ forcedColors: "active", colorScheme: scheme });
      await expect.poll(() => lost(page)).toEqual([]);
    });
  }
}

test("a button that cannot be used keeps its words", async ({ page }) => {
  await tools(page);
  await page.emulateMedia({ forcedColors: "active", colorScheme: "dark" });
  await page.goto(`/settings?${PINNED}&view=design`, { waitUntil: "networkidle" });
  const off = page.locator("button:disabled").filter({ hasText: /\w/ });
  expect(await off.count()).toBeGreaterThan(1);
  const words = await off.evaluateAll((all) =>
    all.map((el) => (window as unknown as { wordsOf: (el: Element) => number }).wordsOf(el)),
  );
  expect(Math.min(...words)).toBeGreaterThan(3);
  // and it cannot be taken for one that can be used
  const colour = (name: string) =>
    page
      .getByRole("button", { name, exact: true })
      .first()
      .evaluate((el) => getComputedStyle(el).color);
  expect(await colour("Disabled")).not.toBe(await colour("Secondary"));
});

test("what is chosen can be told from what is not", async ({ page }) => {
  await page.emulateMedia({ forcedColors: "active", colorScheme: "dark" });
  await page.setViewportSize({ width: 1280, height: 1000 });
  const ground = (l: ReturnType<Page["locator"]>) =>
    l.evaluate((el) => getComputedStyle(el).backgroundColor);
  await page.goto(`/spectral?${PINNED}`, { waitUntil: "networkidle" });

  const three = page.getByRole("button", { name: "3D", exact: true });
  expect(await ground(three)).not.toBe(
    await ground(page.getByRole("button", { name: "2D", exact: true })),
  );
  const link = page.getByRole("link", { name: "View as table" });
  const linkText = await link.evaluate((el) => {
    const probe = Object.assign(document.createElement("a"), { href: "#" });
    probe.style.color = "LinkText";
    el.after(probe);
    const colour = getComputedStyle(probe).color;
    probe.remove();
    return colour;
  });
  await expect(link).toHaveCSS("color", linkText);
  const nav = page.getByRole("navigation", { name: "Main" });
  expect(await ground(nav.getByRole("link", { name: "Spectral" }))).not.toBe(
    await ground(nav.getByRole("link", { name: "Clients" })),
  );
  const truth = page.getByRole("switch", { name: "Simulation ground truth" });
  const off = await ground(truth);
  await truth.click();
  await expect(truth).toBeChecked();
  // Its colour changes on the way there, not at once.
  await expect.poll(() => ground(truth)).not.toBe(off);

  await page.goto(`/studio?${PINNED}`, { waitUntil: "networkidle" });
  const under = (tab: string) =>
    page
      .getByRole("tab", { name: tab, exact: true })
      .evaluate((el) => getComputedStyle(el).borderBottomColor);
  expect(await under("Scenarios")).not.toBe(await under("Sessions"));

  await page.goto(`/clients?${PINNED}&client=client-04`, { waitUntil: "networkidle" });
  // In every cell, because the first column lies over the row when a table scrolls sideways.
  const row = page.locator('tr[aria-current="true"], tr[aria-selected="true"]').first();
  const marks = await row
    .locator("td, th")
    .evaluateAll((cells) => cells.map((c) => getComputedStyle(c).boxShadow));
  expect(marks.length).toBeGreaterThan(2);
  expect(marks).not.toContain("none");
  await expectNoAxeViolations(page);
});
