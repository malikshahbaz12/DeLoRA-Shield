/** The figure of a round's life on the chain: which phases a round has behind it. */
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ContractPhase } from "./abi";
import type { ChainReport, ChainRound } from "./readChain";
import { RoundLife } from "./RoundLife";

const NOW = 1_798_161_769n;
const report = (status: ChainReport["status"]): ChainReport => ({
  status,
  reported: 1,
  disputeDeadline: NOW,
  appealDeadline: NOW,
});
const round = (phase: ContractPhase, found: ChainReport | null = null): ChainRound => ({
  id: 7n,
  phase,
  commitDeadline: NOW,
  revealDeadline: NOW,
  reportDeadline: NOW,
  modelVersion: "distilbert-lora-r8",
  committed: 5,
  revealed: 5,
  report: found,
});

/** The state of each phase, in order; the firewall's own row has none. */
const states = () =>
  within(screen.getByRole("list", { name: "Phases of a round on the chain" }))
    .getAllByRole("listitem")
    .map((li) => li.getAttribute("data-state"));

describe("RoundLife", () => {
  it.each<[string, ChainRound, (string | null)[]]>([
    ["commits", round("COMMIT"), ["active", "pending", null, "pending", "pending"]],
    ["reveals", round("REVEAL"), ["done", "active", null, "pending", "pending"]],
    [
      "a report",
      round("VERIFYING", report("PROPOSED")),
      ["done", "done", null, "active", "pending"],
    ],
    ["a slash", round("FINALIZED", report("EXECUTED")), ["done", "done", null, "done", "done"]],
    [
      "a cancelled report",
      round("FINALIZED", report("CANCELLED")),
      ["done", "done", null, "done", "done"],
    ],
    // closed by the operator: nobody was reported, so the contract never was in VERIFYING
    ["no report", round("FINALIZED"), ["done", "done", null, "skipped", "done"]],
  ])("a round with %s", (_case, r, expected) => {
    render(<RoundLife on={{ round: r, now: NOW }} />);
    expect(states()).toEqual(expected);
    // one place says where the round stands
    expect(screen.getAllByText(/^Round 7: /)).toHaveLength(1);
    expect(document.querySelectorAll("[aria-current=step]")).toHaveLength(1);
  });

  it("skips the reveals of a round that nobody revealed in", () => {
    render(<RoundLife on={{ round: { ...round("FINALIZED"), revealed: 0 }, now: NOW }} />);
    expect(states()).toEqual(["done", "skipped", null, "skipped", "done"]);
  });

  it("without a chain it only explains", () => {
    render(<RoundLife />);
    const none = "not-available";
    expect(states()).toEqual([none, none, null, none, none]);
    expect(document.querySelectorAll("[aria-current]")).toHaveLength(0);
    expect(screen.queryByText(/^Round \d/)).toBeNull();
  });

  it("on a chain without a round every phase is still to come", () => {
    render(<RoundLife on={{ round: null, now: NOW }} />);
    expect(states()).toEqual(["pending", "pending", null, "pending", "pending"]);
  });

  it("explains its marks in words", () => {
    render(<RoundLife />);
    const key = screen.getByRole("list", { name: "Marks" });
    expect(
      within(key)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      "stake is free",
      "stake is locked",
      "hash sent",
      "update shown",
      "Allowed",
      "Quarantined",
      "Blocked",
      "burned",
    ]);
  });
});
