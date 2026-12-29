import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { OutcomeBars, outcomeOf } from "./OutcomeBars";
import { RoleMix } from "./RoleMix";
import { RoundTicks } from "./RoundTicks";
import { whatChanged } from "./SaveConflict";
import { SmallMultiples } from "./SmallMultiples";

type Scoreboard = Schemas["Scoreboard"];
const board = body("studio-scoreboard") as Scoreboard;

describe("RoleMix", () => {
  it("draws one ring per node, twenty to a line, and says the numbers", () => {
    render(<RoleMix honest={15} malicious={8} />);
    const drawing = screen.getByRole("img", { name: "15 honest, 8 malicious" });
    const rings = [...drawing.querySelectorAll("circle")];
    expect(rings).toHaveLength(23);
    expect(new Set(rings.map((r) => r.getAttribute("cy"))).size).toBe(2);
    // dashed = malicious: the shape says it, not a colour
    const dashed = rings.filter((r) => r.hasAttribute("stroke-dasharray"));
    expect(dashed).toHaveLength(8);
    expect(dashed.every((r) => r.dataset.role === "malicious")).toBe(true);
  });

  it("draws nothing for a network without nodes", () => {
    const { container } = render(<RoleMix honest={0} malicious={0} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("RoundTicks", () => {
  const states = () =>
    [...screen.getByTestId("round-ticks").children].map((c) => (c as HTMLElement).dataset.state);

  it("has one tick per round: finished, running, still to come", () => {
    render(<RoundTicks done={2} total={5} running />);
    expect(states()).toEqual(["done", "done", "running", "left", "left"]);
  });

  it("shows no running round while nothing runs, or after the last one", () => {
    const { rerender } = render(<RoundTicks done={2} total={3} />);
    expect(states()).toEqual(["done", "done", "left"]);
    rerender(<RoundTicks done={3} total={3} running />);
    expect(states()).toEqual(["done", "done", "done"]);
  });

  it("becomes one bar when ticks would be too thin to count", () => {
    render(<RoundTicks done={30} total={120} />);
    const ticks = screen.getByTestId("round-ticks");
    expect(ticks.children).toHaveLength(1);
    expect((ticks.firstElementChild as HTMLElement).style.width).toBe("25%");
  });
});

describe("OutcomeBars", () => {
  it("splits a round's four counts by role", () => {
    const first = board.rounds[0];
    if (first === undefined) throw new Error("the recorded scoreboard has no round");
    const m = first.matrix;
    expect(outcomeOf(m, "malicious")).toEqual({
      excluded: m.malicious_excluded,
      merged: m.malicious_merged,
    });
    expect(outcomeOf(m, "honest")).toEqual({
      excluded: m.honest_excluded,
      merged: m.honest_merged,
    });
  });

  it("keeps the place of the rounds still to come, so it fills while the session runs", () => {
    const total = board.rounds.length + 3;
    render(<OutcomeBars rounds={board.rounds} total={total} />);
    const chart = screen.getByRole("img", { name: /^Honest updates/ });
    expect(chart.querySelectorAll("[data-round]")).toHaveLength(board.rounds.length);
    expect(within(chart).getByText(String(total - 1))).toBeInTheDocument();
  });

  it("says each round's numbers on hover", () => {
    render(<OutcomeBars rounds={board.rounds} total={board.rounds.length} />);
    const m = board.rounds[0]?.matrix;
    const all = (m?.malicious_excluded ?? 0) + (m?.malicious_merged ?? 0);
    expect(
      screen.getByText(
        `Round 0: ${String(m?.malicious_excluded)} of ${String(all)} malicious updates excluded`,
        { selector: "title" },
      ),
    ).toBeInTheDocument();
  });

  it("draws before the first round has finished", () => {
    render(<OutcomeBars rounds={[]} total={4} />);
    expect(screen.getAllByRole("img")).toHaveLength(2);
  });
});

describe("SmallMultiples", () => {
  const draw = (values: (number | null)[]) =>
    render(
      <SmallMultiples
        label="Recall"
        kind="bar"
        rounds={[0, 1]}
        yMax={1}
        format={(v) => `${String(v * 100)}%`}
        items={[{ id: "a", title: "FedAvg", values }]}
      />,
    );

  it("tells 'zero in every round' from 'nothing measured'", () => {
    const { unmount } = draw([0, 0]);
    expect(screen.getByText("0% in every round")).toBeInTheDocument();
    unmount();
    draw([null, null]);
    expect(screen.queryByText(/in every round/)).not.toBeInTheDocument();
  });

  it("leaves a gap where a round was not measured", () => {
    draw([0.5, null]);
    const bars = screen.getByRole("img", { name: "Recall, FedAvg" }).querySelectorAll("rect");
    expect([...bars].map((b) => b.dataset.value)).toEqual(["0.5"]);
  });
});

describe("what a colleague changed", () => {
  const read = { name: "Ring", mode: "synthetic", rounds: 4, seed: 0 } as const;
  it.each([
    [{}, "Its nodes were changed."],
    [{ name: "Late" }, "Its name is “Late” now."],
    [{ name: "Late", seed: 3 }, "Its name is “Late” now, and it has seed 3."],
    [{ rounds: 1, seed: 3 }, "It has 1 round, seed 3 now."],
    [{ mode: "real" as const }, "It has the real mode now."],
  ])("%j", (change, words) => {
    expect(whatChanged(read, { ...read, ...change })).toBe(words);
  });
});
