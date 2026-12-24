import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ClientRow, Schemas } from "../api/client";
import { formatRate, formatScore } from "../lib/format";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const round = body("round") as Schemas["RoundDetail"];
const clients = (body("clients") as { items: ClientRow[] }).items;
const projection = body("projection") as Schemas["Projection"];
const threshold = round.result.threshold?.value ?? Number.NaN;
const scoreOf = (c: ClientRow) => (c.scores as Record<string, number>).projected_peer ?? Number.NaN;
const above = clients.filter((c) => scoreOf(c) > threshold);
const PAGE = "/spectral" + RUN;

/** jsdom lays nothing out: give every chart the width it has on a 1440 px window. */
const wide = () => vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1136);
afterEach(() => vi.restoreAllMocks());

const trace = async () => within(await screen.findByTestId("statistic-chart"));
const needle = async (id: string) =>
  (await trace()).getByRole("button", { name: new RegExp(` of ${id}: `) });
const answerRound = (result: Partial<Schemas["RoundResult"]>) => {
  server.use(
    http.get("*/api/v1/experiments/:exp/rounds/:round", () =>
      HttpResponse.json({ ...round, result: { ...round.result, ...result } } as never),
    ),
  );
};
/** "translate(12px, 30px)" */
const placeOf = (el: Element): [number, number] => {
  const m = /translate\((-?[\d.]+)px, (-?[\d.]+)px\)/.exec((el as SVGElement).style.transform);
  if (m === null) throw new Error(`no place: ${el.outerHTML.slice(0, 120)}`);
  return [Number(m[1]), Number(m[2])];
};

describe("the round's scores", () => {
  it("follow the answer and the plots it is read from, before the log", async () => {
    renderRoute(PAGE);
    await trace();
    await screen.findByTestId("scatter-2d");
    const titles = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(titles).toEqual([
      expect.stringMatching(/^One direction holds [\d.]+% of this round$/),
      "Projected peer score of every client",
      "Verdict log",
    ]);
  });

  it("are written over every needle above the threshold, as recorded, and over no other", async () => {
    wide();
    renderRoute(PAGE);
    expect(above.length).toBeGreaterThan(1);
    const scores = (await trace()).queryAllByTestId("needle-score");
    for (const c of clients) {
      const label = scores.find((s) => s.dataset.client === c.client_id) ?? null;
      if (scoreOf(c) > threshold) expect(label).toHaveTextContent(formatScore(scoreOf(c)));
      else expect(label).toBeNull();
    }
  });
});

describe("the flat plot of the clients", () => {
  it("places every client at its recorded coordinates, read on the ticks of the frame", async () => {
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    const at = (axis: "x" | "y") => {
      const ticks = [...scatter.querySelectorAll<SVGElement>(`[data-axis="${axis}"]`)].map((t) => ({
        value: Number(t.dataset.value),
        px: Number(t.dataset.at),
      }));
      const [a, b] = [ticks[0], ticks.at(-1)];
      if (a === undefined || b === undefined || a.value === b.value) throw new Error("no ticks");
      return (v: number) => a.px + ((v - a.value) / (b.value - a.value)) * (b.px - a.px);
    };
    const [x, y] = [at("x"), at("y")];
    for (const p of projection.points) {
      const mark = within(scatter).getByRole("button", { name: new RegExp(`^${p.client_id},`) });
      const place = placeOf(mark);
      expect(place[0]).toBeCloseTo(x(p.raw[0] ?? 0), 0);
      expect(place[1]).toBeCloseTo(y(p.raw[1] ?? 0), 0);
    }
    // one unit is as long across as it is up
    expect(x(1) - x(0)).toBeCloseTo(y(0) - y(1), 6);
  });

  it("names the selected client beside its mark", async () => {
    renderRoute(`${PAGE}&client=client-04`);
    // the open drawer hides the page behind it from assistive technology, not from the eye
    const scatter = await screen.findByTestId("scatter-2d");
    expect(within(scatter).getByTestId("client-name")).toHaveTextContent(/^client-04$/);
  });

  it("names nobody while nothing is selected", async () => {
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    expect(within(scatter).queryByTestId("client-name")).toBeNull();
  });
});

describe("clients on one spot", () => {
  /** A synthetic ring sends eight equal updates: its marks cover each other. */
  const ring = ["client-04", "client-08", "client-09"];
  const pile = () => {
    const spot = projection.points.find((p) => p.client_id === ring[0]);
    if (spot === undefined) throw new Error("not recorded");
    const points = projection.points.map((p) =>
      ring.includes(p.client_id) ? { ...p, raw: spot.raw, normalised: spot.normalised } : p,
    );
    server.use(
      http.get("*/api/v1/experiments/:exp/rounds/:round/projection", () =>
        HttpResponse.json({ ...projection, points } as never),
      ),
    );
  };

  it("are counted beside their mark", async () => {
    pile();
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    const said = within(scatter).getAllByTestId("pile");
    expect(said).toHaveLength(1);
    expect(said[0]).toHaveTextContent(/^3 clients$/);
  });

  it("stay counted when one of them is named", async () => {
    pile();
    renderRoute(`${PAGE}&client=client-08`);
    const scatter = await screen.findByTestId("scatter-2d");
    expect(within(scatter).getByTestId("client-name")).toHaveTextContent(/^client-08 and 2 more$/);
    expect(within(scatter).queryByTestId("pile")).toBeNull();
  });

  it("are not claimed where every client can be seen", async () => {
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    expect(within(scatter).queryByTestId("pile")).toBeNull();
  });
});

describe("a client under the pointer", () => {
  it("is named in the plot when the reader points at its score, without a ring", async () => {
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    await userEvent.hover(await needle("client-04"));
    expect(within(scatter).getByTestId("client-name")).toHaveTextContent(/^client-04$/);
    // a ring means "selected" or "attacker in the simulation", never "pointed at" (ADR-006)
    expect(scatter.querySelectorAll('[data-testid="truth-ring"]')).toHaveLength(0);
    await userEvent.unhover(await needle("client-04"));
    expect(within(scatter).queryByTestId("client-name")).toBeNull();
  });

  it("is marked in the round trace when the reader points at it in the plot", async () => {
    renderRoute(PAGE);
    const scatter = await screen.findByTestId("scatter-2d");
    const point = within(scatter).getByRole("button", { name: /^client-15,/ });
    await userEvent.hover(point);
    expect(await needle("client-15")).toHaveAttribute("data-pointed", "true");
    expect(await needle("client-04")).not.toHaveAttribute("data-pointed");
    await userEvent.unhover(point);
    expect(await needle("client-15")).not.toHaveAttribute("data-pointed");
  });
});

describe("the spectrum", () => {
  it("carries the first eigenvalue's share, which is the recorded ratio", async () => {
    renderRoute(PAGE);
    expect(await screen.findByTestId("scree-chart")).toHaveTextContent(
      `${formatRate(round.result.spectral_ratio)} of the total`,
    );
  });

  it("labels a threshold on the spectrum with its value and its method", async () => {
    answerRound({
      threshold: { value: 0.2823, method: "null p99", statistic: "spectral_ratio" },
      decision_rule: "v1",
    });
    renderRoute(PAGE);
    const line = await within(await screen.findByTestId("scree-chart")).findByTestId(
      "threshold-line",
    );
    expect(line).toHaveTextContent("threshold 28.2%");
    expect(line).toHaveTextContent("null p99");
  });
});

describe("how Stage 1 decided", () => {
  const panel = async () => {
    const title = await screen.findByRole("heading", { name: "How Stage 1 decided" });
    const section = title.closest("section");
    if (section === null) throw new Error("the panel is not a section");
    return section;
  };

  it("is the Stage 1 rule of the policy that scored the round, with a way to that policy", async () => {
    renderRoute(PAGE);
    const section = await panel();
    await waitFor(() => {
      expect(section).toHaveTextContent(`Projected peer score above ${formatScore(threshold)}`);
    });
    expect(section).not.toHaveTextContent("File type");
    const link = within(section).getByRole("link", { name: "Open policy 0.3.0" });
    expect(link.getAttribute("href")).toMatch(/^\/policy\?.*version=0\.3\.0/);
  });

  it("is read from the policy of synthetic rounds too, which stands beside the catalogue", async () => {
    answerRound({
      policy_version: "0.0.2",
      decision_rule: "v1",
      threshold: { value: 0.2823, method: "null p99", statistic: "spectral_ratio" },
    });
    renderRoute(PAGE);
    const section = await panel();
    await waitFor(() => {
      expect(section).toHaveTextContent("Spectral ratio of the round above 0.282");
    });
    expect(within(section).getByRole("link", { name: "Open policy 0.0.2" })).toBeInTheDocument();
  });

  it("falls back on the round's own record when the policy is not in the catalogue", async () => {
    answerRound({
      policy_version: "0.1.0",
      decision_rule: "v1",
      threshold: { value: 0.2823, method: "null p99", statistic: "spectral_ratio" },
    });
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/policies/")) asked.push(request.url);
    });
    renderRoute(PAGE);
    const section = await panel();
    await waitFor(() => {
      expect(section).toHaveTextContent("Policy 0.1.0 is not in the catalogue");
    });
    server.events.removeAllListeners("request:start");
    // the catalogue's list has told already: a failed request would stand in every visitor's console
    expect(asked).toEqual([]);
    expect(section).toHaveTextContent("rule v1");
    expect(section).toHaveTextContent("spectral ratio above 0.282 (null p99)");
    expect(within(section).queryByRole("link")).toBeNull();
  });
});

describe("how Stage 1 decided, for a role that may not read policies", () => {
  it("is told from the round's record, without asking for the policy", async () => {
    let asked = false;
    server.use(
      fixtureHandler("auth-me-viewer"),
      http.get("*/api/v1/policies/:version", () => {
        asked = true;
        return new HttpResponse(null, { status: 403 });
      }),
    );
    renderRoute(PAGE);
    const said = await screen.findByText(/rule v2/, { selector: "p" });
    expect(said).toHaveTextContent(
      `projected peer score above ${formatScore(threshold)} (null p99)`,
    );
    expect(said).not.toHaveTextContent("catalogue");
    expect(asked).toBe(false);
  });
});

describe("the verdict log", () => {
  it("gives every excluded client its score, and keeps the allowed ones short", async () => {
    renderRoute(PAGE);
    const list = await screen.findByRole("list", { name: "Verdict log" });
    const lines = within(list).getAllByRole("listitem");
    for (const [i, c] of clients.filter((c) => c.verdict !== "ALLOW").entries()) {
      expect(lines[i]).toHaveTextContent(c.client_id);
      expect(lines[i]).toHaveTextContent(formatScore(scoreOf(c)));
    }
    const allowed = clients.filter((c) => c.verdict === "ALLOW");
    const short = lines.slice(clients.length - allowed.length);
    short.forEach((line, i) => {
      expect(line).toHaveTextContent(new RegExp(`^${allowed[i]?.client_id ?? "?"}\\s*Allowed$`));
    });
  });
});
