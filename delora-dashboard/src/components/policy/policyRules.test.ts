import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { formatScore } from "../../lib/format";
import { body } from "../../test/fixtures";
import { paramGroup, policyRules, type PolicyRule } from "./policyRules";

type Doc = Record<string, unknown>;
const policy = (version: string) => (body(`policy-${version}`) as Schemas["PolicyDetail"]).content;
const v1 = policy("0.2.0");
const v2 = policy("0.3.0");
const stage1 = (doc: Doc) => doc.stage1 as Doc;
const text = (rule: PolicyRule | undefined) =>
  rule?.when
    .map((c) => [c.text, c.value, c.after].filter((x) => x !== undefined).join(" "))
    .join(rule.join === "and" ? " and " : ", or ");
const byId = (doc: Doc, id: string) => policyRules(doc).find((r) => r.id === id);

describe("policyRules", () => {
  it("reads rule v2 as one threshold per client", () => {
    expect(policyRules(v2).map((r) => [r.id, r.verdict])).toEqual([
      ["stage0", "REJECT"],
      ["stage1", "QUARANTINE"],
      ["rest", "ALLOW"],
    ]);
    const tau = stage1(v2).tau_projected_peer as number;
    expect(text(byId(v2, "stage1"))).toBe(`Projected peer score above ${formatScore(tau)}`);
  });

  it("reads rule v1 as three thresholds that must all be passed", () => {
    const rule = byId(v1, "stage1");
    expect(rule?.join).toBe("and");
    expect(rule?.when.map((c) => c.path)).toEqual([
      "stage1.tau_ratio",
      "stage1.tau_peer",
      "stage1.tau_spectral",
    ]);
    for (const c of rule?.when ?? []) {
      const key = c.path?.split(".")[1] ?? "";
      expect(c.value).toBe(formatScore(stage1(v1)[key] as number));
    }
  });

  it("takes every value of a rule from the parameter it names", () => {
    for (const doc of [v1, v2]) {
      for (const c of policyRules(doc).flatMap((r) => [...r.when, ...(r.note ? [r.note] : [])])) {
        if (c.path === undefined) continue;
        const [section = "", key = ""] = c.path.split(".");
        expect((doc[section] as Doc)[key], c.path).toBeDefined();
      }
    }
  });

  it("adds a rule for each optional check that is switched on, and only then", () => {
    const on = {
      ...v2,
      stage1: {
        ...stage1(v2),
        norm_bound: true,
        tau_norm_z: 3.5,
        alignment: true,
        tau_align_reference: -0.1,
        tau_align_cohort: null,
      },
    };
    expect(text(byId(on, "norm"))).toBe("Update size (robust z) above 3.500");
    // a threshold without a fitted value is said to have none, not shown as zero
    expect(text(byId(on, "alignment"))).toContain("a value that is not fitted yet");
    expect(byId(v2, "norm")).toBeUndefined();
    expect(byId(v2, "alignment")).toBeUndefined();
  });

  it("blocks only what Stage 1 quarantined and Stage 2 has seen persist", () => {
    const two = { ...v2, stage2: { k: 3, tau_persist: 0.8 } };
    const persistent = byId(two, "persistent");
    expect(persistent?.verdict).toBe("BLOCK");
    expect(text(persistent)).toBe(
      "Quarantined by Stage 1 in this round and persistence above 0.800 and for 3 rounds in a row",
    );
    expect(byId(two, "probation")?.verdict).toBe("QUARANTINE");
    expect(policyRules(v2).some((r) => r.verdict === "BLOCK")).toBe(false);
  });

  it("has no Stage 1 rule when the policy switches the stage off", () => {
    const off = { ...v2, stage1: { ...stage1(v2), enabled: false } };
    expect(byId(off, "stage1")).toBeUndefined();
  });
});

describe("paramGroup", () => {
  it("puts a parameter under its stage", () => {
    expect(paramGroup("stage1.tau_ratio")).toBe("Stage 1, spectral");
    expect(paramGroup("stage2.k")).toBe("Stage 2, temporal");
    expect(paramGroup("attribution.enabled")).toBe("Attack attribution");
    expect(paramGroup("version")).toBe("General");
  });
});
