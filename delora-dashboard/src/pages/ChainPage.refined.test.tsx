/**
 * Phase 3, T3.8: the Chain page shows one structure whether or not the contracts are deployed, and
 * no figure that it did not read from a chain. The chain is a recorded local one (test/msw/chain.ts).
 * With a bridge the page shows its ledger: ChainPage.ledger.test.tsx.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import { formatMoment } from "../lib/format";
import { catchDownloads, parseCsv } from "../test/csv";
import { body } from "../test/fixtures";
import { chainHandler } from "../test/msw/chain";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const RPC = "http://127.0.0.1:8545";
const PHASES = ["COMMIT", "REVEAL", "VERIFYING", "FINALIZED"];
const CONTRACTS = [
  "RoundCoordinator",
  "SlashingEngine",
  "StakingVault",
  "RoundSeals",
  "DeLoRAToken",
];
/** The recorded chain is from before the seals (ADR-028). */
const ON_THE_CHAIN = CONTRACTS.filter((c) => c !== "RoundSeals");

beforeEach(() => {
  // The recorded chain runs ahead of the clock; without this the tests would age.
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-23T17:30:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const phases = () => screen.findByRole("list", { name: "Phases of a round on the chain" });
/** The row of a phase in the figure, by the name the contract gives it. */
const phase = async (name: string) => {
  const row = within(await phases())
    .getAllByRole("listitem")
    .find((li) => within(li).queryByText(name) !== null);
  if (row === undefined) throw new Error(`no phase ${name}`);
  return row;
};

describe("Chain page, nothing deployed", () => {
  it("says what that means: nobody can lose a stake yet", async () => {
    renderRoute("/chain" + RUN);
    expect(await screen.findByText(/written and tested, not deployed/)).toBeInTheDocument();
    expect(screen.getByText(/Nobody can lose a stake yet/)).toHaveTextContent(
      "the firewall's verdicts only decide whose update is merged",
    );
  });

  it("explains the four phases and where the firewall stands between them", async () => {
    renderRoute("/chain" + RUN);
    const rows = within(await phases()).getAllByRole("listitem");
    expect(rows).toHaveLength(PHASES.length + 1);
    const text = rows.map((r) => r.textContent);
    expect(text[0]).toContain("COMMIT");
    expect(text[1]).toContain("REVEAL");
    expect(text[2]).toContain("Off the chain");
    expect(text[3]).toContain("VERIFYING");
    expect(text[4]).toContain("FINALIZED");
    // only BLOCK is reported (ADR-020 A3); this is what a reader gets wrong most easily
    expect(rows[2]).toHaveTextContent(/Quarantined client is left out of the merge and keeps its/);
    expect(rows[2]).toHaveTextContent(/only a Blocked client is reported/);
    expect(rows[1]).toHaveTextContent(/never slashed for it/);
    // each phase names what it writes, as the events table will show it
    expect(rows[0]).toHaveTextContent("CommitmentRecorded");
    expect(rows[1]).toHaveTextContent("UpdateRevealed");
    expect(rows[2]).toHaveTextContent("RoundSealed");
    expect(rows[3]).toHaveTextContent("AnomalyReportProposed");
    expect(rows[4]).toHaveTextContent("SlashingFinalized");
  });

  it("shows no figure at all outside the commands", async () => {
    const { container } = renderRoute("/chain" + RUN);
    await phases();
    const main = container.querySelector("main");
    const copy = main?.cloneNode(true) as HTMLElement;
    for (const code of copy.querySelectorAll("code, nav")) code.remove();
    // a milestone is a name, not a reading
    expect(copy.textContent.replace(/\bmilestone M\d/g, "")).not.toMatch(/\d/);
    expect(screen.queryByText("Latest block")).toBeNull();
    expect(screen.queryByRole("grid", { name: "Chain events" })).toBeNull();
  });

  it("lists the contracts with what each does, and that they are not audited", async () => {
    renderRoute("/chain" + RUN);
    const list = await screen.findByRole("list", { name: "Contracts" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((r) => CONTRACTS.find((c) => r.textContent.startsWith(c)))).toEqual(CONTRACTS);
    expect(screen.getByText(/not audited/i)).toHaveTextContent(/token has no value/i);
    expect(screen.queryByText("Not on any chain")).toBeNull();
  });

  it("gives the commands for a local chain complete, in their order", async () => {
    renderRoute("/chain" + RUN);
    const steps = await screen.findByRole("list", { name: "Steps for a local chain" });
    const commands = within(steps)
      .getAllByRole("button", { name: /^Copy command / })
      .map((b) => b.getAttribute("aria-label")?.replace("Copy command ", ""));
    // targets of the Makefile: the bridge tells the API which contracts there are
    expect(commands).toEqual(["make chain", "make bridge", "make rehearse"]);
  });
});

describe("Chain page on a running chain", () => {
  const open = (instead: Record<string, unknown> = {}) => {
    server.use(fixtureHandler("chain-status-anvil"), chainHandler(instead));
    return renderRoute("/chain" + RUN);
  };
  const reading = async (label: string) => {
    const strip = await screen.findByRole("group", { name: "Chain" });
    const name = await within(strip).findByText(label);
    const tile = name.parentElement;
    if (tile === null) throw new Error(`no tile ${label}`);
    return tile;
  };

  it("reads the network, the block, the round and its phase", async () => {
    open();
    await waitFor(async () => {
      expect(await reading("Latest block")).toHaveTextContent("72");
    });
    expect(await reading("Network")).toHaveTextContent("Anvil (local)");
    expect(await reading("Network")).toHaveTextContent("Chain id 31337");
    expect(await reading("Current round")).toHaveTextContent("4");
    expect(await reading("Current round")).toHaveTextContent("distilbert-lora-r8");
    expect(await reading("Phase")).toHaveTextContent("VERIFYING");
  });

  it("says that no bridge has seen the contracts, and how to start one", async () => {
    open();
    const said = await screen.findByText(/No bridge has seen these contracts yet/);
    expect(said.parentElement).toHaveTextContent("make bridge");
  });

  it("marks where the current round stands, with what it waits for", async () => {
    open();
    const until = formatMoment("2026-12-25T04:22:53.000Z");
    const here = await screen.findByText(`1 client is reported and may appeal until ${until}.`, {
      exact: false,
    });
    expect(await phase("VERIFYING")).toContainElement(here);
    expect(await phase("VERIFYING")).toHaveAttribute("aria-current", "step");
    expect(await phase("VERIFYING")).toHaveAttribute("data-state", "active");
    expect(await phase("COMMIT")).toHaveAttribute("data-state", "done");
    expect(await phase("REVEAL")).toHaveAttribute("data-state", "done");
    expect(await phase("FINALIZED")).toHaveAttribute("data-state", "pending");
    // what it says of the current round is a reading; everything else explains
    expect(within(await phases()).getAllByText(/^Round 4/)).toHaveLength(1);
  });

  it("shows the events with readable fields, newest first", async () => {
    open();
    const grid = await screen.findByRole("grid", { name: "Chain events" });
    const rows = within(grid).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("AnomalyReportProposed");
    expect(rows[0]).toHaveTextContent("reported 0x15d34A…2C6A65");
    const slash = rows.find((r) => r.textContent.includes("SlashingFinalized"));
    expect(slash).toHaveTextContent("burned 50 DLORA");
    expect(
      within(slash ?? grid).getAllByTitle("50.000000000000000002 DLORA").length,
    ).toBeGreaterThan(0);
    // no amount in wei, no deadline in seconds, no hash that runs out of the table
    for (const row of rows) expect(row.textContent).not.toMatch(/\d{9,}|0x[0-9a-fA-F]{20,}/);
    expect(
      within(grid)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Block", "Contract", "Event", "Round", "Fields", "Transaction"]);
  });

  it("writes the events to a file with every value in full", async () => {
    const files = catchDownloads();
    open();
    await screen.findByRole("grid", { name: "Chain events" });
    await userEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(files[0]?.name).toBe("chain-31337-events.csv");
    const [header, ...rows] = parseCsv((await files[0]?.blob.text()) ?? "");
    expect(header).toEqual(["Block", "Contract", "Event", "Round", "Fields", "Transaction"]);
    const slash = rows.find((r) => r[2] === "SlashingFinalized");
    expect(slash?.[4]).toBe(
      "slashedNodes=1, burned=50000000000000000002, redistributed=49999999999999999998",
    );
    expect(slash?.[5]).toMatch(/^0x[0-9a-f]{64}$/);
  });

  it("shows the reporter that the contract accepts, and warns when the API names another", async () => {
    open();
    const strip = await screen.findByRole("group", { name: "Chain" });
    expect(
      await within(strip).findByTitle("0x70997970C51812dc3A010C7d01b50e0d17dc79C8"),
    ).toBeInTheDocument();
    const warning = await screen.findByText("Another reporter");
    expect(warning.parentElement).toHaveTextContent("0x709979…dc79C8");
    expect(warning.parentElement).toHaveTextContent("0xf39Fd6…b92266");
  });

  it("warns when the chain is not the one the API is configured for", async () => {
    open({ eth_chainId: "0x1" });
    const warning = await screen.findByText("Chain id mismatch");
    expect(warning.parentElement).toHaveTextContent("The RPC reports chain 1");
  });

  it("says which contracts have code and which address is empty", async () => {
    open({ eth_getCode: "0x" });
    await waitFor(() => {
      expect(screen.getAllByText("No code at this address")).toHaveLength(ON_THE_CHAIN.length);
    });
    expect(screen.queryByText("Code deployed")).toBeNull();
  });

  it("does not call it a gap that older contracts keep no seals", async () => {
    open();
    const list = await screen.findByRole("list", { name: "Contracts" });
    const row = within(list)
      .getAllByRole("listitem")
      .find((r) => r.textContent.startsWith("RoundSeals"));
    expect(row).toHaveTextContent("Not part of these contracts");
    expect(within(list).queryByText("No address configured")).toBeNull();
  });

  it("names a contract that does not answer, instead of leaving a dash alone", async () => {
    open({ eth_call: "0x" });
    await waitFor(async () => {
      expect(await reading("Current round")).toHaveTextContent("RoundCoordinator did not answer");
    });
    expect(await reading("Phase")).toHaveTextContent("—");
    expect(screen.queryByText(/^Round \d/)).toBeNull();
  });

  it("shows a chain before its first round without a phase", async () => {
    const zero = `0x${"0".repeat(64)}`;
    open({ eth_call: zero, eth_getLogs: [] });
    await waitFor(async () => {
      expect(await reading("Current round")).toHaveTextContent("No round has been opened yet");
    });
    expect(await screen.findByText(/No round or slashing events/)).toBeInTheDocument();
    for (const name of PHASES) expect(await phase(name)).toHaveAttribute("data-state", "pending");
  });

  it("says that the chain does not answer, how to start it, and tries again", async () => {
    let up = false;
    server.use(
      fixtureHandler("chain-status-anvil"),
      http.post(RPC, () => (up ? undefined : HttpResponse.error())),
      chainHandler(),
    );
    renderRoute("/chain" + RUN);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The chain does not answer");
    expect(alert).toHaveTextContent(RPC);
    // viem's own message lists the request body, which helps nobody here
    expect(alert).not.toHaveTextContent("Request body");
    expect(await reading("Latest block")).toHaveTextContent("—");
    up = true;
    await userEvent.click(within(alert).getByRole("button", { name: "Retry" }));
    await waitFor(async () => {
      expect(await reading("Latest block")).toHaveTextContent("72");
    });
    expect(screen.queryByText("The chain does not answer")).toBeNull();
  });

  it("does not make a link of an address of a file: its author is any client", async () => {
    open();
    const grid = await screen.findByRole("grid", { name: "Chain events" });
    expect(within(grid).getAllByText(/ipfs:/).length).toBeGreaterThan(0);
    expect(within(grid).queryAllByRole("link")).toHaveLength(0);
  });

  it("passes on what the node refuses, in its own words", async () => {
    open({ eth_getLogs: new Error("query returned more than 10000 results") });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The chain could not be read");
    expect(alert).toHaveTextContent("query returned more than 10000 results");
    expect(alert).not.toHaveTextContent("Request body");
  });

  it("keeps what it read when the chain stops, and says from when it is", async () => {
    let up = true;
    server.use(
      fixtureHandler("chain-status-anvil"),
      http.post(RPC, () => (up ? undefined : HttpResponse.error())),
      chainHandler(),
    );
    const { client } = renderRoute("/chain" + RUN);
    await waitFor(async () => {
      expect(await reading("Latest block")).toHaveTextContent("72");
    });
    up = false;
    await client.invalidateQueries({ queryKey: ["chain-reads"] });
    const told = await screen.findByText(/The values below were read at \d\d:\d\d:\d\d/);
    expect(told).toHaveTextContent(`No answer from ${RPC}`);
    expect(await reading("Latest block")).toHaveTextContent("72");
  });
});

describe("Chain page on a public network without an RPC endpoint", () => {
  it("says what is missing instead of loading for ever, and still links the contracts", async () => {
    const anvil = body("chain-status-anvil") as Schemas["ChainStatus"];
    const sepolia: Schemas["ChainStatus"] = {
      ...anvil,
      mode: "sepolia",
      network: "Arbitrum Sepolia",
      chain_id: 421614,
      explorer_url: "https://sepolia.arbiscan.io",
    };
    server.use(http.get(`${apiBaseUrl()}/api/v1/chain/status`, () => HttpResponse.json(sepolia)));
    renderRoute("/chain" + RUN);
    expect(await screen.findByText("None: set VITE_CHAIN_RPC_URL")).toBeInTheDocument();
    expect(screen.getByText(/No RPC endpoint is set/)).toBeInTheDocument();
    expect(screen.queryByText("Reading the chain…")).toBeNull();
    const strip = screen.getByRole("group", { name: "Chain" });
    expect(within(strip).queryByRole("status", { name: "Loading" })).toBeNull();
    expect(screen.getByRole("link", { name: "Explorer: RoundCoordinator" })).toHaveAttribute(
      "href",
      `https://sepolia.arbiscan.io/address/${anvil.contracts.RoundCoordinator ?? ""}`,
    );
  });
});

describe("Chain page, simulated chain", () => {
  it("keeps the figure as an explanation and claims no reading", async () => {
    server.use(fixtureHandler("chain-status-simulated"));
    renderRoute("/chain" + RUN);
    expect(await screen.findByText("Chain simulation mode")).toBeInTheDocument();
    for (const name of PHASES)
      expect(await phase(name)).toHaveAttribute("data-state", "not-available");
    const list = screen.getByRole("list", { name: "Contracts" });
    expect(within(list).getAllByText("No address configured")).toHaveLength(2);
  });
});
