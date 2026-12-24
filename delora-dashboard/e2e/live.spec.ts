/**
 * The console follows a run that is still going. A recorded round is written into the runs folder
 * again and again, file by file in the engine's order, while pages are open; every step waits for
 * the page itself, and the delay from the last byte to the screen is reported as an annotation.
 *
 * It writes files, so it never touches the real runs/: give it a scratch copy that the API under
 * test reads, or it is skipped.
 *
 *   cp -r ../runs /tmp/runs
 *   DELORA_API_RUNS_DIR=/tmp/runs E2E_LIVE_RUNS=/tmp/runs npx playwright test live.spec.ts
 */
import fs from "node:fs";
import path from "node:path";

import { expect, test, type Page, type WebSocketRoute } from "@playwright/test";

import { API_URL, collectErrors } from "./helpers.js";

const RUNS = process.env.E2E_LIVE_RUNS ?? "";
/** The recorded round that is replayed: 20 clients, 13 allowed, 7 quarantined. */
const SOURCE = { experiment: "e2_detection", cell: "backdoor-r0.4-a0.5-s0", round: "round-000" };
/** How long a new round may take to appear; measured medians are around one second. */
const SOON = 5_000;

test.skip(RUNS === "", "writes run files: needs E2E_LIVE_RUNS, a scratch copy of runs/");
test.describe.configure({ mode: "serial" });

const id = (i: number) => `round-${String(i).padStart(3, "0")}`;

/** One run folder of our own inside the scratch copy. */
class Replay {
  readonly exp: string;
  private readonly name: string;
  private readonly root: string;
  private readonly dir: string;
  private readonly lines: string[];

  constructor(name: string) {
    this.name = name;
    this.root = path.join(RUNS, name);
    this.dir = path.join(this.root, "cell");
    this.exp = `${name}--cell`;
    fs.rmSync(this.root, { recursive: true, force: true });
    fs.mkdirSync(this.dir, { recursive: true });
    this.lines = fs
      .readFileSync(path.join(RUNS, SOURCE.experiment, "audit.jsonl"), "utf-8")
      .split("\n")
      .filter((l) => l.includes(SOURCE.cell) && l.includes(`"${SOURCE.round}"`))
      .slice(-20);
  }

  /** Inputs, then one verdict line per client, then the result, then the merged adapter. */
  write(i: number): number {
    const from = path.join(RUNS, SOURCE.experiment, SOURCE.cell, SOURCE.round);
    const to = path.join(this.dir, id(i));
    const own = (text: string) =>
      text
        .replaceAll(`${SOURCE.experiment}/${SOURCE.cell}`, `${this.name}/cell`)
        .replaceAll(SOURCE.round, id(i));
    fs.mkdirSync(to);
    fs.writeFileSync(
      path.join(to, "manifest.json"),
      own(fs.readFileSync(path.join(from, "manifest.json"), "utf-8")),
    );
    for (const line of this.lines) {
      fs.appendFileSync(path.join(this.dir, "audit.jsonl"), `${own(line)}\n`);
    }
    const part = path.join(to, ".round_result.part");
    fs.writeFileSync(part, own(fs.readFileSync(path.join(from, "round_result.json"), "utf-8")));
    fs.renameSync(part, path.join(to, "round_result.json"));
    return Date.now();
  }

  remove() {
    fs.rmSync(this.root, { recursive: true, force: true });
  }
}

const open = async (page: Page, route: string, exp: string, round: string, more = "") => {
  await page.goto(`${route}?exp=${exp}&round=${round}${more}`);
  await expect(page.getByRole("combobox", { name: "Round" })).toHaveText(round);
  await expect(page.getByRole("status", { name: "Live events: Live" })).toBeVisible();
};

/** Resolves once the API's index lists the run. */
const listed = (page: Page, exp: string) =>
  expect
    .poll(async () => (await page.request.get(`${API_URL}/api/v1/experiments`)).text())
    .toContain(exp);

const note = (what: string, ms: number) => {
  test.info().annotations.push({ type: `${what}-ms`, description: String(ms) });
};

test("the newest round takes its place on the page by itself", async ({ page }) => {
  const errors = collectErrors(page);
  const run = new Replay("e2e_live_follow");
  try {
    run.write(0);
    await listed(page, run.exp);
    await open(page, "/", run.exp, id(0));
    for (const i of [1, 2]) {
      const written = run.write(i);
      await expect(page.getByRole("combobox", { name: "Round" })).toHaveText(id(i), {
        timeout: SOON,
      });
      await expect(page.getByRole("button", { name: /^Quarantined ?7\b/ })).toBeVisible();
      note(`round-${String(i)}`, Date.now() - written);
      await expect(page).toHaveURL(new RegExp(`round=${id(i)}`));
    }
    expect(errors).toEqual([]);
  } finally {
    run.remove();
  }
});

test("a slow API does not hold the page back while rounds keep finishing", async ({ page }) => {
  const run = new Replay("e2e_live_slow");
  const ANSWER_MS = 1_500;
  const LAST = 8;
  const interrupted: string[] = [];
  page.on("requestfailed", (r) => {
    if (/\/(experiments|rounds)$/.test(new URL(r.url()).pathname)) interrupted.push(r.url());
  });
  try {
    run.write(0);
    await listed(page, run.exp);
    await open(page, "/", run.exp, id(0));
    // From here on every answer takes longer than the time between two rounds.
    await page.route("**/api/v1/**", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, ANSWER_MS));
      await route.continue();
    });
    const shown = page.getByRole("combobox", { name: "Round" });
    let written = 0;
    for (let i = 1; i <= LAST; i += 1) {
      written = run.write(i);
      await page.waitForTimeout(1_000);
    }
    expect(await shown.textContent()).not.toBe(id(0)); // it moved on while rounds kept coming
    await expect(shown).toHaveText(id(LAST), { timeout: SOON + ANSWER_MS });
    note("last-round", Date.now() - written);
    expect(interrupted).toEqual([]);
  } finally {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    run.remove();
  }
});

test("an older round stays on screen, and the new one is offered", async ({ page }) => {
  const run = new Replay("e2e_live_offer");
  try {
    run.write(0);
    run.write(1);
    await listed(page, run.exp);
    await open(page, "/clients", run.exp, id(0));
    run.write(2);
    const offer = page.getByRole("button", { name: /New round available: round-002/ });
    await expect(offer).toBeVisible({ timeout: SOON });
    await expect(page.getByRole("combobox", { name: "Round" })).toHaveText(id(0));
    await offer.click();
    await expect(page.getByRole("combobox", { name: "Round" })).toHaveText(id(2));
    await expect(offer).toBeHidden();
  } finally {
    run.remove();
  }
});

test("pause holds the page still; continue catches up", async ({ page }) => {
  const run = new Replay("e2e_live_pause");
  try {
    run.write(0);
    await listed(page, run.exp);
    await open(page, "/audit", run.exp, id(0), "&order=newest");
    const rows = page.getByRole("grid", { name: "Audit records" }).getByRole("row");
    await expect(rows.nth(1)).toContainText(id(0));

    const written = run.write(1);
    await expect(rows.nth(1)).toContainText(id(1), { timeout: SOON });
    note("audit-line", Date.now() - written);

    await page.getByRole("button", { name: "Pause live updates" }).click();
    await expect(page.getByRole("status", { name: "Live events: Paused" })).toBeVisible();
    run.write(2);
    await page.waitForTimeout(3_000);
    await expect(rows.nth(1)).toContainText(id(1));

    await page.getByRole("button", { name: "Continue live updates" }).click();
    await expect(rows.nth(1)).toContainText(id(2), { timeout: SOON });
  } finally {
    run.remove();
  }
});

/**
 * What stands between the page and the API: a cable that can be pulled, and a server that restarts.
 * The API behind it is the real one and keeps running, so the tests beside this one do not notice.
 */
async function wire(page: Page) {
  let connected = true;
  let deaf = false;
  let restarted = false;
  const sockets = new Set<WebSocketRoute>();
  await page.routeWebSocket(/\/api\/v1\/ws\/events/, (socket) => {
    if (!connected) {
      void socket.close();
      return;
    }
    sockets.add(socket);
    if (restarted) {
      // An API that has just started has forgotten the events and counts from the beginning.
      socket.send(
        JSON.stringify({
          schema_version: "1.0",
          type: "resync",
          seq: 0,
          ts: new Date().toISOString(),
          experiment: null,
          round: null,
          payload: { reason: "since_seq is outside the replay buffer; refetch", latest_seq: 0 },
        }),
      );
      return;
    }
    socket.connectToServer().onMessage((message) => {
      if (!deaf) socket.send(message);
    });
  });
  await page.route("**/api/v1/**", (route) =>
    connected ? route.continue() : route.abort("connectionrefused"),
  );
  return {
    pull() {
      connected = false;
      for (const socket of sockets) void socket.close();
      sockets.clear();
    },
    plugIn(after: "cut" | "restart") {
      restarted = after === "restart";
      connected = true;
    },
    /** The socket stays open, but its events are lost. */
    lose(events: boolean) {
      deaf = events;
    },
  };
}

for (const after of ["cut", "restart"] as const) {
  const what = after === "cut" ? "a cut connection" : "a restart of the API";
  test(`${what}: the page keeps what it shows, says so, and catches up`, async ({ page }) => {
    const run = new Replay(`e2e_live_${after}`);
    try {
      const cable = await wire(page);
      run.write(0);
      await listed(page, run.exp);
      await open(page, "/", run.exp, id(0));
      const round = page.getByRole("combobox", { name: "Round" });
      const quarantined = page.getByRole("button", { name: /^Quarantined ?7\b/ });

      cable.pull();
      await expect(
        page.getByRole("status", { name: /^Live events: (Reconnecting|Offline)$/ }),
      ).toBeVisible();
      run.write(1);
      run.write(2);
      await page.waitForTimeout(6_000); // longer than the page waits before it asks again
      await expect(round).toHaveText(id(0));
      await expect(quarantined).toBeVisible();

      const back = Date.now();
      cable.plugIn(after);
      await expect(page.getByRole("status", { name: "Live events: Live" })).toBeVisible({
        timeout: 35_000, // the longest pause between two attempts is 30 s
      });
      await expect(round).toHaveText(id(2), { timeout: SOON });
      await expect(quarantined).toBeVisible();
      note(`after-${after}`, Date.now() - back);
    } finally {
      await page.unrouteAll({ behavior: "ignoreErrors" });
      run.remove();
    }
  });
}

test("events that never arrived are made up for by the next one", async ({ page }) => {
  const run = new Replay("e2e_live_missed");
  try {
    const cable = await wire(page);
    run.write(0);
    await listed(page, run.exp);
    await open(page, "/", run.exp, id(0));
    const round = page.getByRole("combobox", { name: "Round" });

    cable.lose(true);
    // the last refetch for the first round's own events must not be the one that finds the second
    await page.waitForTimeout(1_000);
    run.write(1);
    await page.waitForTimeout(3_000);
    await expect(round).toHaveText(id(0)); // it cannot know yet

    cable.lose(false);
    run.write(2);
    await expect(round).toHaveText(id(2), { timeout: SOON });
    await round.click();
    await expect(page.getByRole("option", { name: id(1) })).toBeVisible();
  } finally {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    run.remove();
  }
});
