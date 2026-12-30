/**
 * Small windows and long names (Q-14). A name may have 120 characters and no space: it is cut or
 * broken where it stands, and pushes nothing away. No text lies over another, no page is wider than
 * its window, and whatever can be pressed is 24 px in size or has that much room (WCAG 2.5.8).
 */
import { readFileSync } from "node:fs";

import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";

import { API_URL, PAGES, PINNED } from "./helpers.js";
import { makeComparison, makeScenario, studioEnabled } from "./studioApi.js";

/** The widest letter: the longest name that the API takes. */
const LONG = "W".repeat(120);
/** The same for a node, whose name may have 48 characters; two nodes keep two names. */
const longNode = (id: string) => "W".repeat(Math.max(0, 48 - id.length)) + id;
const COMPARED = "/studio/comparisons/recorded";

const recorded = (name: string) =>
  (
    JSON.parse(
      readFileSync(new URL(`../src/test/fixtures/${name}.json`, import.meta.url), "utf8"),
    ) as { body: object }
  ).body;

/** Every name that a person chose, as long as it may be. */
function longNames(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(longNames);
  if (typeof value !== "object" || value === null) return value;
  return Object.fromEntries(
    Object.entries(value).map(([k, v]) => [
      k,
      typeof v !== "string"
        ? longNames(v)
        : k === "name" && "id" in value
          ? LONG
          : k === "node_id" || k === "client_id"
            ? longNode(v)
            : v,
    ]),
  );
}

async function open(page: Page, url: string) {
  // The page before may be asking again just now: its answers are finished and the page is gone
  // before the next one opens, or the answer would be taken away while it is being read.
  await page.unrouteAll({ behavior: "wait" });
  await page.goto("about:blank");
  await page.route(
    /\/api\/v1\/(studio\/(scenarios|sessions|comparisons)|live\/runs|experiments)/,
    async (r) => {
      if (r.request().url().includes("/comparisons/recorded")) {
        await r.fulfill({ json: longNames(recorded("studio-comparison")) });
        return;
      }
      const response = await r.fetch();
      if (!response.ok() || !(response.headers()["content-type"] ?? "").includes("json"))
        await r.fulfill({ response });
      else await r.fulfill({ response, json: longNames(await response.json()) });
    },
  );
  await page.goto(url, { waitUntil: "networkidle" });
  await expect(page.locator("main h1")).toBeVisible();
}

test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

/** What a reader can see of every piece of text, and which pieces lie over another. */
const collisions = (page: Page) =>
  page.evaluate(() => {
    interface Piece {
      text: string;
      el: Element;
      left: number;
      right: number;
      top: number;
      bottom: number;
    }
    const pieces: Piece[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
      const el = node.parentElement;
      if (el === null || (node.textContent ?? "").trim() === "") continue;
      if (el.closest("script, style, noscript, option, .sr-only, title") !== null) continue;
      if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const r of Array.from(range.getClientRects())) {
        // The letters themselves, without the air above and below them.
        const air = r.height * 0.2;
        let [left, right, top, bottom] = [r.left, r.right, r.top + air, r.bottom - air];
        for (let p: Element | null = el; p !== null; p = p.parentElement) {
          const style = getComputedStyle(p);
          if (style.overflowX === "visible" && style.overflowY === "visible") continue;
          if (p === document.body || p === document.documentElement) continue;
          const c = p.getBoundingClientRect();
          left = Math.max(left, c.left);
          right = Math.min(right, c.right);
          top = Math.max(top, c.top);
          bottom = Math.min(bottom, c.bottom);
        }
        if (right - left > 1 && bottom - top > 1)
          pieces.push({ text: (node.textContent ?? "").trim(), el, left, right, top, bottom });
      }
    }
    // A notice lies over the page, and what stays in place while the page scrolls lies over that.
    const planeOf = (el: Element) => {
      for (let p: Element | null = el; p !== null; p = p.parentElement) {
        const { position } = getComputedStyle(p);
        if (position === "fixed" || position === "sticky") return position;
      }
      return "page";
    };
    const plane = pieces.map((p) => planeOf(p.el));
    const out = new Set<string>();
    pieces.forEach((a, i) => {
      for (let j = i + 1; j < pieces.length; j += 1) {
        const b = pieces[j];
        if (b === undefined || a.el === b.el || plane[i] !== plane[j]) continue;
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
        const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (w > 1.5 && h > 1.5) out.add(`"${a.text.slice(0, 40)}" and "${b.text.slice(0, 40)}"`);
      }
    });
    return [...out];
  });

/** What can be pressed, is smaller than 24 px and has something else to press within that room. */
const tooSmall = (page: Page) =>
  page.evaluate(() => {
    const kinds =
      'a[href], button, input, select, textarea, summary, [role="button"], [role="tab"], ' +
      '[role="switch"], [role="checkbox"], [role="combobox"], [role="separator"][tabindex]';
    const all = Array.from(document.querySelectorAll(kinds)).filter((el) => {
      const r = el.getBoundingClientRect();
      // The bars and points of a drawing stand where their values put them (the "essential"
      // exception); a table on the page or one click away holds the same.
      if (el.closest("svg, .sr-only") !== null) return false;
      return r.width > 1 && r.height > 1 && el.checkVisibility();
    });
    const boxes = all.map((el) => el.getBoundingClientRect());
    // A notice lies over the page: what is under it is not beside it.
    const plane = all.map((el) => {
      for (let p: Element | null = el; p !== null; p = p.parentElement)
        if (getComputedStyle(p).position === "fixed") return true;
      return false;
    });
    const middle = (r: DOMRect) => [r.left + r.width / 2, r.top + r.height / 2] as const;
    const small = (r: DOMRect) => r.width < 23.5 || r.height < 23.5;
    return all.flatMap((el, i) => {
      const r = boxes[i];
      if (r === undefined || !small(r)) return [];
      // The exception for a link in a sentence.
      const words = (e: Element | null) => (e?.textContent ?? "").trim().length;
      if (
        el.tagName === "A" &&
        getComputedStyle(el).display === "inline" &&
        words(el.parentElement) > words(el) + 3
      )
        return [];
      const [x, y] = middle(r);
      const near = all.find((other, j) => {
        const o = boxes[j];
        if (o === undefined || j === i || plane[j] !== plane[i]) return false;
        if (other.contains(el) || el.contains(other)) return false;
        if (small(o)) {
          const [ox, oy] = middle(o);
          return Math.hypot(ox - x, oy - y) < 24;
        }
        const dx = Math.max(o.left - x, 0, x - o.right);
        const dy = Math.max(o.top - y, 0, y - o.bottom);
        return Math.hypot(dx, dy) < 12;
      });
      if (near === undefined) return [];
      const name = (e: Element) =>
        `"${(e.getAttribute("aria-label") ?? e.textContent).trim().slice(0, 40)}"`;
      return [
        `${name(el)} is ${String(Math.round(r.width))} by ${String(Math.round(r.height))} px beside ${name(near)}`,
      ];
    });
  });

async function addresses(request: APIRequestContext): Promise<string[]> {
  const urls = [
    ...PAGES.map(([path]) => `${path}?${PINNED}`),
    `/studio?${PINNED}&mode=sessions`,
    `/studio?${PINNED}&mode=comparisons`,
    `/studio?${PINNED}&mode=quick`,
    COMPARED,
  ];
  if (!(await studioEnabled(request))) return urls;
  const scenario = await makeScenario(request, "Long names", 1);
  const session = await request.post(`${API_URL}/api/v1/studio/sessions`, {
    data: { scenario_id: scenario },
  });
  const { id } = (await session.json()) as { id: string };
  return [
    ...urls,
    `/studio/scenarios/${scenario}`,
    `/studio/sessions/${id}`,
    `/studio/comparisons/${await makeComparison(request, scenario)}`,
  ];
}

for (const width of [390, 768, 1024, 1440]) {
  test(`with the longest names every page keeps its shape at ${String(width)} px`, async ({
    page,
    request,
  }) => {
    test.setTimeout(150_000);
    await page.setViewportSize({ width, height: 900 });
    const wrong: string[] = [];
    for (const url of await addresses(request)) {
      await open(page, url);
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      const where = new URL(page.url()).pathname + (/mode=\w+/.exec(page.url())?.[0] ?? "");
      if (wide > 0) wrong.push(`${where} is ${String(wide)} px too wide`);
      wrong.push(...(await collisions(page)).map((x) => `${where} draws ${x} over each other`));
      wrong.push(...(await tooSmall(page)).map((x) => `${where}: ${x}`));
    }
    expect(wrong).toEqual([]);
  });
}

test("the list of scenarios keeps its last column beside the presets, whatever the names", async ({
  page,
  request,
}) => {
  test.skip(!(await studioEnabled(request)), "the Studio is switched off");
  await makeScenario(request, "Long names", 1);
  for (const width of [1400, 1440, 1599]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, `/studio?${PINNED}`);
    const box = page.getByRole("grid", { name: "Scenarios" }).locator("..");
    await expect(box).toBeVisible();
    expect(await box.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
  }
});

test("an address that names something endless keeps the page in its window", async ({ page }) => {
  const endless = "a".repeat(200);
  const wrong: string[] = [];
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    for (const [path, says] of [
      [`/?exp=${endless}`, "No run is named"],
      [`/clients?${PINNED.replace(/round=.*/, `round=${endless}`)}`, "This run has no round"],
      [`/live?live=${endless}`, /No live run is named|Live nodes are off/],
      [`/policy?version=${endless}`, "is not in the catalogue"],
      [`/studio/scenarios/${endless}`, /Show all scenarios|disabled|Not accepted/],
      [`/studio/sessions/${endless}`, /Show all sessions|disabled|Not accepted/],
    ] as const) {
      await page.goto(path);
      await expect(page.getByRole("main").getByText(says).first()).toBeVisible();
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      if (wide > 0)
        wrong.push(`${path.slice(0, 24)} at ${String(width)} px is ${String(wide)} px too wide`);
    }
  }
  expect(wrong).toEqual([]);
});

test("the two drawings of Spectral end on one line", async ({ page }) => {
  // At 1280 px the spectrum's words take a line more, and it ends that much lower.
  for (const width of [1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/spectral?${PINNED}`, { waitUntil: "networkidle" });
    const foot = async (drawing: Locator) => {
      const b = await drawing.boundingBox();
      return b === null ? NaN : Math.round(b.y + b.height);
    };
    const cloud = await foot(page.getByTestId("cluster-3d"));
    const spectrum = await foot(page.getByRole("group", { name: /eigenvalues; the largest/ }));
    expect(Math.abs(cloud - spectrum), `at ${String(width)} px`).toBeLessThanOrEqual(8);
  }
});
