import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { RUN } from "../app/router.test";
import { matrixRows, OUTCOMES } from "../components/attacks/attackModel";
import { formatRate } from "../lib/format";
import { VERDICTS } from "../lib/verdicts";
import { body } from "../test/fixtures";
import { renderRoute } from "../test/render";

const recorded = body("attacks") as Schemas["RunAttacks"];
const attributed = body("attacks-attributed") as Schemas["RunAttacks"];
const round = recorded.rounds[0];
if (round === undefined) throw new Error("the recorded run has no round");
const attackers = round.clients.filter((c) => c.actual !== "honest");

const matrix = () => screen.findByRole("grid", { name: "Verdict of each client in each round" });

describe("matrixRows", () => {
  it("lists every client once, attackers first", () => {
    const rows = matrixRows(recorded.rounds, true);
    expect(rows).toHaveLength(round.clients.length);
    expect(rows.slice(0, attackers.length).map((r) => r.clientId)).toEqual(
      attackers.map((c) => c.client_id),
    );
  });

  it("does not reveal attackers, by label or by order, when the ground truth is hidden", () => {
    const rows = matrixRows(recorded.rounds, false);
    expect(rows.every((r) => r.attack === null)).toBe(true);
    const flagged = round.clients.filter((c) => c.verdict !== "ALLOW").map((c) => c.client_id);
    expect(rows.slice(0, flagged.length).map((r) => r.clientId)).toEqual(flagged);
  });

  it("leaves a gap where a client did not take part", () => {
    const later = { ...round, round_id: "round-001", clients: round.clients.slice(1) };
    const rows = matrixRows([round, later], false);
    const gone = rows.find((r) => r.clientId === round.clients[0]?.client_id);
    expect(gone?.cells[1]).toBeUndefined();
  });
});

describe("Attack monitor", () => {
  it("shows each recorded verdict, the round's rates and who attacked", async () => {
    renderRoute("/attacks" + RUN);
    const grid = await matrix();
    for (const c of round.clients) {
      const name = `${VERDICTS[c.verdict].label}: ${c.client_id}, ${round.round_id}`;
      expect(within(grid).getByRole("link", { name })).toHaveAttribute(
        "href",
        expect.stringContaining(`client=${c.client_id}`),
      );
    }
    const caught = within(grid).getByRole("row", { name: /Attackers caught/ });
    expect(caught).toHaveTextContent(formatRate(round.recall));
    expect(within(grid).getAllByText("Malicious")).toHaveLength(attackers.length);
    // attack success was not measured in this run, so it has no row (never a made-up zero)
    expect(within(grid).queryByText(/Attack success/)).not.toBeInTheDocument();
  });

  it("hides everything the firewall cannot know when the ground truth is switched off", async () => {
    const { router } = renderRoute("/attacks" + RUN);
    const grid = await matrix();
    await userEvent.click(screen.getByRole("switch", { name: "Simulation ground truth" }));
    await waitFor(() => {
      expect(within(grid).queryByText("Malicious")).not.toBeInTheDocument();
    });
    expect(router.state.location.search).toContain("truth=hidden");
    expect(within(grid).queryByText(/Attackers caught/)).not.toBeInTheDocument();
    expect(screen.queryByText("Attack settings")).not.toBeInTheDocument();
    expect(screen.queryByText("Attackers this round")).not.toBeInTheDocument();
  });

  it("moves between verdicts with the arrow keys from one Tab stop", async () => {
    renderRoute("/attacks" + RUN);
    const grid = await matrix();
    const links = within(grid).getAllByRole("link");
    expect(links.filter((l) => l.tabIndex === 0)).toHaveLength(1);
    links[0]?.focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(links[1]).toHaveFocus();
    expect(links.filter((l) => l.tabIndex === 0)).toEqual([links[1]]);
    await userEvent.keyboard("{ArrowUp}{ArrowUp}");
    expect(links[0]).toHaveFocus();
  });

  it("sets suspected against actual attacks, and says when one was not identified", async () => {
    renderRoute(`/attacks?exp=${attributed.experiment_id}&round=round-000`);
    const table = await screen.findByRole("table", {
      name: "Suspected attack of each flagged client",
    });
    const cells = attributed.rounds.flatMap((r) => r.clients).filter((c) => c.attribution);
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(cells.length);
    for (const outcome of ["correct", "not_identified"] as const) {
      expect(within(table).getAllByText(OUTCOMES[outcome].label)).toHaveLength(
        cells.filter((c) => c.attribution_outcome === outcome).length,
      );
    }
  });

  it("says why a flagged round names no attack under a policy without attribution", async () => {
    renderRoute("/attacks" + RUN);
    expect(await screen.findByText(/has no attribution rules/)).toBeInTheDocument();
  });
});
