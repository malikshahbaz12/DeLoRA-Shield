import { describe, expect, it } from "vitest";

import { formatShare } from "./format";
import { runName, runText, type NamedRun } from "./runName";

const run = (
  experiment: string,
  variant: string | null,
  rest: Partial<NamedRun> = {},
): NamedRun => ({
  experiment,
  variant,
  lab: false,
  ...rest,
});
const words = (experiment: string, variant: string | null, rest: Partial<NamedRun> = {}) => {
  const n = runName(run(experiment, variant, rest));
  return [n.group, runText(n, { short: true }), runText(n)];
};

describe("what a run is, in words", () => {
  it("reads attack, attackers, alpha and seed from the name of a sweep run", () => {
    expect(words("e2_detection", "backdoor-r0.4-a0.5-s0")).toEqual([
      "e2_detection",
      "Backdoor 40%, α 0.5, seed 0",
      "Backdoor, 40% attackers, α 0.5, seed 0",
    ]);
    expect(words("p2_03_heldout", "sign_flip-r0.6-a0.5-s3")[2]).toBe(
      "Sign flip, 60% attackers, α 0.5, seed 3",
    );
    expect(runName(run("e2_detection", "backdoor-r0.4-a0.5-s0"))).toMatchObject({
      what: "Backdoor",
      attackers: 0.4,
      clients: null,
      alpha: 0.5,
      seed: 0,
    });
  });

  it("says that nobody attacked, and how many clients there were", () => {
    expect(words("e1_null", "none-r0-a0.1-s2").slice(1)).toEqual([
      "No attack, α 0.1, seed 2",
      "No attack, α 0.1, seed 2",
    ]);
    expect(words("e5_scaling", "none-n40-a0.5-s0")[2]).toBe("No attack, 40 clients, α 0.5, seed 0");
  });

  it("names the way of merging in a run without the firewall", () => {
    expect(words("m2_vulnerability", "trimmed_mean-r0.6").slice(1)).toEqual([
      "Trimmed mean, 60% attackers",
      "Trimmed mean, 60% attackers",
    ]);
    expect(words("m2_vulnerability", "fedavg-r0")[2]).toBe("FedAvg, no attackers");
  });

  it("reads the settings of a training run, whose rounds sit directly in its folder", () => {
    expect(words("p2_07_v3_fw_r0.2-s14", null)).toEqual([
      "p2_07_v3_fw",
      "20% attackers, seed 14",
      "20% attackers, seed 14",
    ]);
    expect(words("p2_07_v3_off_r0-s10", null)[2]).toBe("no attackers, seed 10");
    expect(words("p3_05_ad_all-b0.5-s30", null)[0]).toBe("p3_05_ad_all-b0.5");
    expect(words("p3_05_ad_all-b0.5-s30", null)[2]).toBe("seed 30");
  });

  it("calls a Studio run by the name of its session", () => {
    const studio = run("studio", "4eaf3c4221a64e0f", { lab: true, lab_mode: "synthetic" });
    expect(runName(studio, "Late-joining ring")).toMatchObject({
      group: "Studio sessions",
      what: "Late-joining ring",
    });
    expect(runName(studio).what).toBe("Session 4eaf3c42");
  });

  it("calls a live run by the name it was given", () => {
    const live = run("live", "a3661589e3a6478f");
    expect(runName(live, "Campus laptops")).toMatchObject({
      group: "Live runs",
      folder: false,
      what: "Campus laptops",
    });
    expect(runName(live).what).toBe("Live run a3661589");
  });

  it("knows a session and a quick run before their first round has a manifest", () => {
    expect(runName(run("studio", "4eaf3c4221a64e0f"), "Late-joining ring")).toMatchObject({
      group: "Studio sessions",
      what: "Late-joining ring",
    });
    expect(runText(runName(run("lab", "20261217-153319-real-s0")))).toBe("Quick run, seed 0");
  });

  it("calls a Detection Lab run a quick run", () => {
    const n = runName(run("lab", "20261222-163417-synthetic-s0", { lab: true }));
    expect(n.group).toBe("Quick runs");
    expect(runText(n)).toBe("Quick run, seed 0");
  });

  it("calls a run that was made for the chain a chain rehearsal", () => {
    const n = runName(run("lab", "rehearsal-20261224T002243Z", { lab: true }));
    expect(n.group).toBe("Quick runs");
    expect(runText(n)).toBe("Chain rehearsal");
  });

  it("never guesses: a part it does not know stays as it is written", () => {
    expect(words("smoke_llama_tiny", null)).toEqual(["smoke_llama_tiny", "", ""]);
    expect(words("sweep", "new_attack-r0.3-x7-s1")[2]).toBe(
      "new_attack, 30% attackers, x7, seed 1",
    );
    expect(words("sweep", "new_attack-r0.3-x7-s1")[1]).toBe("new_attack 30%, x7, seed 1");
    expect(words("sweep", "whatever")[2]).toBe("whatever");
    expect(words("sweep", "r0.4")[2]).toBe("40% attackers");
  });
});

describe("formatShare", () => {
  it("writes a share as people say it: no decimals that are zero", () => {
    expect([0, 0.2, 0.125, 1].map((v) => formatShare(v))).toEqual(["0%", "20%", "12.5%", "100%"]);
    expect(formatShare(0.1 + 0.2)).toBe("30%");
    expect(formatShare(null)).toBe("—");
  });
});
