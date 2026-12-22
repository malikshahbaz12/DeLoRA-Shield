import { describe, expect, it } from "vitest";

import roundCoordinatorSource from "../../../../delora-contracts/src/RoundCoordinator.sol?raw";
import slashingEngineSource from "../../../../delora-contracts/src/SlashingEngine.sol?raw";
import { roundCoordinatorFragments, slashingEngineFragments } from "./abi";

/** Events as declared in the Solidity source. A changed parameter type changes the log topic, and
 *  the console would then silently show no such event. */
function solidityEvents(source: string): string[] {
  return [...source.replace(/\/\/.*$/gm, "").matchAll(/\bevent\s+(\w+)\s*\(([^)]*)\)/g)].map(
    (m) => `event ${m[1] ?? ""}(${(m[2] ?? "").replace(/\s+/g, " ").trim()})`,
  );
}

describe("chain ABI fragments", () => {
  it.each([
    ["RoundCoordinator", roundCoordinatorSource, roundCoordinatorFragments],
    ["SlashingEngine", slashingEngineSource, slashingEngineFragments],
  ] as const)("match the events of %s.sol", (_contract, source, fragments) => {
    const declared = solidityEvents(source);
    const mirrored = fragments.filter((f) => f.startsWith("event "));
    expect(mirrored.length).toBeGreaterThan(0);
    for (const event of mirrored) expect(declared).toContain(event);
  });
});
