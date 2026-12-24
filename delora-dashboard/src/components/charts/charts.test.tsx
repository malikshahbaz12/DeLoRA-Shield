import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ClientRow, Schemas } from "../../api/client";
import { formatScore } from "../../lib/format";
import { VERDICTS } from "../../lib/verdicts";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { RoundTrace, standing, traceSentence } from "./RoundTrace";
import { rankText, ScoreCell, ScoreScale } from "./ScoreScale";
import { clientThreshold, leadScore, thresholdFacts, traceData } from "./statistic";

const result = (body("round") as Schemas["RoundDetail"]).result;
const clients = (body("clients") as { items: ClientRow[] }).items;
const KEY = "projected_peer";
const threshold = result.threshold?.value ?? Number.NaN;
const client = (id: string): ClientRow => {
  const found = clients.find((c) => c.client_id === id);
  if (found === undefined) throw new Error(`${id} was not recorded`);
  return found;
};
const score = (c: ClientRow) => (c.scores as Record<string, number>)[KEY] ?? Number.NaN;
/** The same round as decision rule v1 records it: the threshold is on the whole round. */
const roundWide: Schemas["RoundResult"] = {
  ...result,
  threshold: { value: 0.2065, method: "null p99", statistic: "spectral_ratio" },
};
const source = { endpoint: "GET /round" };

describe("the score a verdict rests on", () => {
  it("is the recorded statistic, with one ruler length for every row", () => {
    const lead = leadScore({ result, clients });
    expect(lead).toMatchObject({ key: KEY, threshold });
    expect(lead?.max).toBe(Math.max(...clients.map(score)));
  });

  it("is absent when no single score decides a client", () => {
    expect(leadScore({ result: roundWide, clients })).toBeNull();
    expect(clientThreshold(roundWide, clients)).toBeNull();
    expect(leadScore(undefined)).toBeNull();
  });

  it("reaches the threshold on the ruler even when every score is below it", () => {
    const quiet = clients.filter((c) => score(c) < threshold);
    expect(leadScore({ result, clients: quiet })?.max).toBe(threshold);
  });
});

describe("traceData", () => {
  it("keeps every client, in the order of the numbers in their ids", () => {
    const ids = traceData(
      ["client-10", "client-2", "client-1"].map((id) => ({
        ...client("client-00"),
        client_id: id,
      })),
      KEY,
    ).map((d) => d.client_id);
    expect(ids).toEqual(["client-1", "client-2", "client-10"]);
  });

  it("has no value for a client that was never scored, instead of a zero", () => {
    const rejected = { ...client("client-00"), scores: {}, verdict: "REJECT" as const };
    expect(traceData([rejected], KEY)[0]).toMatchObject({ value: null, verdict: "REJECT" });
  });
});

describe("thresholdFacts", () => {
  it("counts the recorded round and finds the client just below the threshold", () => {
    const data = traceData(clients, KEY);
    const facts = thresholdFacts(data, threshold);
    expect(facts.above).toBe(clients.filter((c) => c.verdict === "QUARANTINE").length);
    expect(facts.scored).toBe(clients.length);
    const below = clients.filter((c) => score(c) <= threshold).map(score);
    expect(facts.closest?.distance).toBeCloseTo(threshold - Math.max(...below), 12);
  });

  it("does not count a score equal to the threshold as above it, as the engine does not", () => {
    const at = { client_id: "a", verdict: "ALLOW" as const, value: threshold };
    expect(thresholdFacts([at], threshold)).toEqual({
      above: 0,
      scored: 1,
      closest: { client_id: "a", distance: 0 },
    });
  });

  it("leaves out clients without a score", () => {
    const none = { client_id: "a", verdict: "REJECT" as const, value: null };
    expect(thresholdFacts([none], threshold)).toEqual({ above: 0, scored: 0, closest: null });
  });
});

describe("words for a place on the ruler", () => {
  it("says which side of the threshold a score is on, and how far", () => {
    expect(standing(0.401, 0.285)).toBe("0.116 above the threshold");
    expect(standing(0.283, 0.285)).toBe("0.002 below the threshold");
    expect(standing(null, 0.285)).toBeNull();
    expect(standing(0.4, null)).toBeNull();
  });

  it.each([
    [1, "Highest of 200"],
    [2, "2nd highest of 200"],
    [3, "3rd highest of 200"],
    [4, "4th highest of 200"],
    [11, "11th highest of 200"],
    [12, "12th highest of 200"],
    [21, "21st highest of 200"],
    [112, "112th highest of 200"],
    [122, "122nd highest of 200"],
  ])("ranks place %d", (place, text) => {
    const all = Array.from({ length: 200 }, (_, i) => 1000 - i);
    expect(rankText(1000 - (place - 1), all)).toBe(text);
  });
});

describe("RoundTrace", () => {
  const draw = (r = result, onSelect = vi.fn(), selectedId: string | null = null) => {
    renderWithClient(
      <RoundTrace
        result={r}
        clients={clients}
        source={source}
        onSelect={onSelect}
        selectedId={selectedId}
      />,
    );
    return onSelect;
  };
  const needles = () =>
    within(screen.getByTestId("round-trace")).getAllByRole("button", { name: /^Projected|^Spec/ });

  it("draws one needle per client at its recorded score, with the verdict in words", () => {
    draw();
    const all = needles();
    expect(all).toHaveLength(clients.length);
    all.forEach((needle, i) => {
      const c = traceData(clients, KEY)[i];
      expect(needle).toHaveAttribute("data-value", String(c?.value));
      expect(needle).toHaveAccessibleName(
        new RegExp(
          `of ${c?.client_id ?? ""}: ${formatScore(c?.value)}, .*\\. ${VERDICTS[c?.verdict ?? "ALLOW"].label}\\.$`,
        ),
      );
    });
    expect(screen.getByTestId("threshold-line")).toHaveTextContent(formatScore(threshold));
  });

  it("draws no line per client when the threshold is on the whole round, and says so", () => {
    draw(roundWide);
    expect(screen.queryByTestId("threshold-line")).not.toBeInTheDocument();
    expect(screen.getByText(/a statistic of the whole round/)).toHaveTextContent(
      "The threshold is on the spectral ratio, a statistic of the whole round, so no line is drawn per client.",
    );
  });

  const onDisplay = (r = result) => {
    renderWithClient(
      <RoundTrace
        result={r}
        clients={clients}
        source={source}
        onSelect={vi.fn()}
        scores
        display={{ title: "Headline" }}
      />,
    );
  };
  const drop = (el: Element | null | undefined) =>
    Number(/, (-?[\d.]+)px\)/.exec(el?.getAttribute("style") ?? "")?.[1]);

  it("draws the firewall as one solid heavy line, over the bars", () => {
    onDisplay();
    const line = screen.getByTestId("threshold-line").querySelector("line");
    expect(line).toHaveAttribute("stroke-width", "2");
    expect(line).not.toHaveAttribute("stroke-dasharray");
  });

  it("keeps the mark of a client that passed just under the line below it", () => {
    onDisplay();
    const line = drop(screen.getByTestId("threshold-line"));
    const mark = (id: string) =>
      drop(
        needles()
          .find((n) => n.getAttribute("aria-label")?.includes(id))
          ?.querySelector("g"),
      );
    expect(mark("client-15")).toBeGreaterThan(line);
    expect(mark("client-04")).toBeLessThan(line);
  });

  it("puts the gauge of a round-wide rule on the clients' scale", () => {
    onDisplay({ ...roundWide, spectral_ratio: 0.391 });
    expect(screen.getByTestId("round-gauge")).toHaveTextContent("The round 0.391");
    expect(within(screen.getByTestId("round-gauge")).getByTestId("threshold-line")).toBeVisible();
  });

  it("is one tab stop; the arrow keys move and Enter opens the client", async () => {
    const user = userEvent.setup();
    const onSelect = draw();
    expect(needles().filter((n) => n.getAttribute("tabindex") === "0")).toHaveLength(1);
    needles()[0]?.focus();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(needles()[2]).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith("client-02");
    await user.keyboard("{End}");
    expect(needles().at(-1)).toHaveFocus();
    await user.keyboard("{ArrowRight}{Home}");
    expect(needles()[0]).toHaveFocus();
  });

  it("marks the selected client", () => {
    draw(result, vi.fn(), "client-04");
    expect(needles().filter((n) => n.getAttribute("aria-pressed") === "true")).toHaveLength(1);
    expect(needles()[4]).toHaveAttribute("aria-pressed", "true");
  });

  it("has the same numbers in a table, with the distance from the threshold", async () => {
    draw();
    await userEvent.click(screen.getByRole("button", { name: /Table/ }));
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(clients.length);
    const above = score(client("client-04")) - threshold;
    expect(rows[4]).toHaveTextContent(`+${formatScore(above)}`);
    const below = threshold - score(client("client-00"));
    expect(rows[0]).toHaveTextContent(`−${formatScore(below)}`);
  });

  it("says so when nobody was scored", () => {
    renderWithClient(
      <RoundTrace
        result={result}
        clients={clients.map((c) => ({ ...c, scores: {} }))}
        source={source}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getByText("No client of this round has a score.")).toBeInTheDocument();
  });

  it("has no sentence about a threshold that was not recorded", () => {
    expect(traceSentence([], { ...result, threshold: null }, true)).toBe(
      "No threshold recorded for this round.",
    );
  });
});

describe("ScoreScale", () => {
  it("says the score, its distance to the threshold and the verdict", () => {
    renderWithClient(
      <ScoreScale
        label="Projected peer score"
        value={0.291}
        others={clients.map(score)}
        threshold={0.285}
        verdict="QUARANTINE"
      />,
    );
    expect(screen.getByRole("img")).toHaveAccessibleName(
      "Projected peer score 0.291: threshold 0.285, 0.006 above it. Quarantined.",
    );
  });

  it("gives the rank when there is no threshold", () => {
    renderWithClient(
      <ScoreScale label="Combined score" value={0.2} others={[0.1, 0.2, 0.3]} verdict="ALLOW" />,
    );
    expect(screen.getByRole("img")).toHaveAccessibleName(
      "Combined score 0.200: 2nd highest of 3. Allowed.",
    );
  });
});

describe("ScoreCell", () => {
  it("shows a dash, not a zero, for a client without a score", () => {
    renderWithClient(<ScoreCell value={null} threshold={0.3} max={0.5} verdict="REJECT" />);
    expect(screen.getByText("—")).toBeInTheDocument();
  });
});
