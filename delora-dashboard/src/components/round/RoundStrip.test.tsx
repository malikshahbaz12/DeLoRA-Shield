import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Schemas } from "../../api/client";
import type { useRunSelection } from "../../app/useRunSelection";
import { body } from "../../test/fixtures";
import { roundName, RoundStrip } from "./RoundStrip";

type Round = Schemas["RoundSummary"];
const recorded = (body("rounds") as Schemas["RoundList"]).items[0];
if (recorded === undefined) throw new Error("the recorded run has no round");
const first: Round = recorded;
const round = (i: number, done = true): Round => ({
  ...first,
  round_id: `round-${String(i).padStart(3, "0")}`,
  result_available: done,
  verdict_counts: done ? first.verdict_counts : null,
});

function draw(rounds: Round[], at: string) {
  const setRound = vi.fn();
  // Only what the strip reads of the selection.
  const sel = { rounds, round: at, setRound } as unknown as ReturnType<typeof useRunSelection>;
  render(<RoundStrip sel={sel} />);
  return setRound;
}
const columns = () =>
  within(screen.getByRole("group", { name: "Rounds of this run" })).getAllByRole("button");

describe("roundName", () => {
  it("says how a round divided, or that it has no result yet", () => {
    const counts = first.verdict_counts ?? {};
    expect(roundName(round(3))).toBe(
      `round-003: ${String(counts.ALLOW)} allowed, ${String(counts.QUARANTINE)} quarantined`,
    );
    expect(roundName(round(4, false))).toBe("round-004: no result yet");
  });
});

describe("RoundStrip", () => {
  it("is not drawn for a run of one round", () => {
    draw([round(0)], "round-000");
    expect(screen.queryByRole("group")).not.toBeInTheDocument();
  });

  it("has a column per round, the open one pressed, and says which one it is", () => {
    draw([round(0), round(1), round(2, false)], "round-001");
    expect(columns()).toHaveLength(3);
    expect(columns().map((c) => c.getAttribute("aria-pressed"))).toEqual([
      "false",
      "true",
      "false",
    ]);
    expect(screen.getByText("Round 2 of 3")).toBeInTheDocument();
  });

  it("draws a round that is still running as an empty, dashed column", () => {
    draw([round(0), round(1, false)], "round-000");
    expect(columns()[0]?.querySelector(".border-dashed")).toBeNull();
    expect(columns()[1]?.querySelector(".border-dashed")).not.toBeNull();
  });

  it("opens a round with a click, and steps with the arrow keys as one tab stop", async () => {
    const user = userEvent.setup();
    const setRound = draw([round(0), round(1), round(2)], "round-001");
    await user.click(screen.getByRole("button", { name: /^round-002/ }));
    expect(setRound).toHaveBeenLastCalledWith("round-002");
    expect(columns().filter((c) => c.tabIndex === 0)).toHaveLength(1);
    columns()[1]?.focus();
    await user.keyboard("{ArrowLeft}");
    expect(setRound).toHaveBeenLastCalledWith("round-000");
    expect(columns()[0]).toHaveFocus();
    await user.keyboard("{ArrowLeft}"); // nothing before the first round
    expect(setRound).toHaveBeenCalledTimes(2);
    await user.keyboard("{End}");
    expect(setRound).toHaveBeenLastCalledWith("round-002");
  });

  it("shows the latest rounds of a long run", () => {
    draw(
      Array.from({ length: 80 }, (_, i) => round(i)),
      "round-079",
    );
    expect(columns()).toHaveLength(56);
    expect(columns().at(-1)).toHaveAccessibleName(/^round-079/);
    expect(screen.getByText("Round 80 of 80")).toBeInTheDocument();
  });
});
