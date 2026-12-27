import { describe, expect, it } from "vitest";

import roundCoordinatorSource from "../../../../delora-contracts/src/RoundCoordinator.sol?raw";
import roundSealsSource from "../../../../delora-contracts/src/RoundSeals.sol?raw";
import slashingEngineSource from "../../../../delora-contracts/src/SlashingEngine.sol?raw";
import {
  CONTRACT_PHASES,
  REPORT_STATUSES,
  roundCoordinatorAbi,
  roundCoordinatorFragments,
  roundSealsFragments,
  slashingEngineAbi,
  slashingEngineFragments,
} from "./abi";

/** Events as declared in the Solidity source. A changed parameter type changes the log topic, and
 *  the console would then silently show no such event. */
function solidityEvents(source: string): string[] {
  return [...source.replace(/\/\/.*$/gm, "").matchAll(/\bevent\s+(\w+)\s*\(([^)]*)\)/g)].map(
    (m) => `event ${m[1] ?? ""}(${(m[2] ?? "").replace(/\s+/g, " ").trim()})`,
  );
}

const body = (source: string, kind: "enum" | "struct", name: string): string => {
  const found = new RegExp(`\\b${kind}\\s+${name}\\s*\\{([^}]*)\\}`).exec(source)?.[1];
  if (found === undefined) throw new Error(`no ${kind} ${name} in the source`);
  return found;
};
const solidityEnum = (source: string, name: string): string[] =>
  body(source, "enum", name)
    .split(",")
    .map((v) => v.trim());

/** The fields of a struct as "type name"; an enum is a uint8 in the ABI. */
function solidityStruct(source: string, name: string): string[] {
  const enums = [...source.matchAll(/\benum\s+(\w+)/g)].map((m) => m[1]);
  return body(source, "struct", name)
    .split(";")
    .map((f) => f.trim().split(/\s+/))
    .filter((f) => f.length === 2)
    .map(([type, field]) => `${enums.includes(type) ? "uint8" : (type ?? "")} ${field ?? ""}`);
}

/** What a function returns, as "type name"; a struct as its fields. */
function outputs(entry: unknown): string[] {
  interface Output {
    type: string;
    name?: string;
    components?: Output[];
  }
  const { outputs: all } = entry as { outputs: Output[] };
  return (all[0]?.components ?? all).map((o) => `${o.type} ${o.name ?? ""}`);
}

describe("chain ABI fragments", () => {
  it.each([
    ["RoundCoordinator", roundCoordinatorSource, roundCoordinatorFragments],
    ["SlashingEngine", slashingEngineSource, slashingEngineFragments],
    ["RoundSeals", roundSealsSource, roundSealsFragments],
  ] as const)("match the events of %s.sol", (_contract, source, fragments) => {
    const declared = solidityEvents(source);
    const mirrored = fragments.filter((f) => f.startsWith("event "));
    expect(mirrored.length).toBeGreaterThan(0);
    for (const event of mirrored) expect(declared).toContain(event);
  });

  // A field added in the middle of a struct moves every value after it: the console would then show
  // one deadline as another, without an error.
  it("read the fields of a round and of a report in the order of the source", () => {
    const rounds = roundCoordinatorAbi.find((f) => f.type === "function" && f.name === "rounds");
    const report = slashingEngineAbi.find((f) => f.type === "function" && f.name === "getReport");
    expect(outputs(rounds)).toEqual(solidityStruct(roundCoordinatorSource, "RoundInfo"));
    expect(outputs(report)).toEqual(solidityStruct(slashingEngineSource, "AnomalyReport"));
  });

  it("name the phases and the states of a report as the source numbers them", () => {
    expect([...CONTRACT_PHASES]).toEqual(solidityEnum(roundCoordinatorSource, "RoundPhase"));
    expect([...REPORT_STATUSES]).toEqual(solidityEnum(slashingEngineSource, "ReportStatus"));
  });

  it("ask only for what can be read, never for a call that changes the chain", () => {
    const all = [...roundCoordinatorFragments, ...slashingEngineFragments];
    const functions = all.filter((f) => f.startsWith("function "));
    expect(functions.length).toBeGreaterThan(0);
    for (const f of functions) expect(f).toMatch(/\) view returns \(/);
  });
});
