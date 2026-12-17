import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { findContract } from "../components/chain/abi";
import { rpcUrlFor } from "../components/chain/useChainReads";
import { RUN } from "../app/router.test";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const anvil = body("chain-status-anvil") as Schemas["ChainStatus"];
const simulated = body("chain-status-simulated") as Schemas["ChainStatus"];
const notDeployed = body("chain-status") as Schemas["ChainStatus"];

describe("chain helpers", () => {
  it("reads from local Anvil only when the API reports an Anvil deployment", () => {
    expect(rpcUrlFor(anvil)).toBe("http://127.0.0.1:8545");
    expect(rpcUrlFor(notDeployed)).toBeNull();
    expect(rpcUrlFor(simulated)).toBeNull();
  });

  it("finds configured contracts by name", () => {
    expect(findContract(anvil.contracts, "roundcoordinator")).toBe(
      anvil.contracts.RoundCoordinator,
    );
    expect(findContract({ RoundCoordinator: "not-an-address" }, "RoundCoordinator")).toBeNull();
  });
});

describe("Chain page", () => {
  it("names the milestone when nothing is deployed", async () => {
    renderRoute("/chain" + RUN);
    expect(
      await screen.findByText("Staking, commit-reveal and slashing contracts"),
    ).toBeInTheDocument();
    expect(screen.getAllByText(notDeployed.milestone, { exact: false }).length).toBeGreaterThan(0);
  });

  it("watermarks a simulated chain and never claims code is deployed", async () => {
    server.use(fixtureHandler("chain-status-simulated"));
    renderRoute("/chain" + RUN);
    expect(await screen.findByText("Chain simulation mode")).toBeInTheDocument();
    expect(screen.getAllByText("SIMULATED CHAIN").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Not on any chain")).toHaveLength(
      Object.keys(simulated.contracts).length,
    );
    expect(screen.queryByText("Code deployed")).toBeNull();
  });
});
