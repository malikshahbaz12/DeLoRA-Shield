import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { formatScore } from "../../lib/format";
import { body } from "../../test/fixtures";
import { policyDoc } from "./policyParams";
import { compareRules, paramGroup, policyRules, type PolicyRule } from "./policyRules";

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

describe("a threshold nothing can pass", () => {
  const measuring = policyDoc(body("policy-0.6.0") as Schemas["PolicyDetail"]);

  it("is said to be infinite, and its rule is never met", () => {
    expect(text(byId(measuring, "stage1"))).toBe("Projected peer score above infinity");
    expect(text(byId(measuring, "alignment"))).toBe(
      "Alignment with the reference training below -infinity, or alignment with the other clients below -infinity",
    );
    expect(policyRules(measuring).map((r) => [r.id, r.never === true])).toEqual([
      ["stage0", false],
      ["stage1", true],
      ["norm", true],
      ["alignment", true],
      ["rest", false],
    ]);
  });

  it("stops a rule only where all of its ways are closed", () => {
    const alignment = (doc: Doc) => ({
      ...v2,
      stage1: { ...stage1(v2), alignment: true, ...doc },
    });
    const one = alignment({ tau_align_reference: "-infinity", tau_align_cohort: -0.2 });
    expect(byId(one, "alignment")?.never).toBeUndefined();
    // rule v1 needs all three: a share is never above 1
    const spike = { ...v1, stage1: { ...stage1(v1), tau_ratio: 1 } };
    expect(byId(spike, "stage1")?.never).toBe(true);
    expect(byId(v1, "stage1")?.never).toBeUndefined();
  });
});

describe("compareRules", () => {
  const five = (body("policy-0.5.0") as Schemas["PolicyDetail"]).content;
  const compared = (a: Doc, b: Doc) => compareRules(policyRules(a), policyRules(b));

  it("says nothing where both versions have the same rule", () => {
    for (const r of compared(v2, v2)) expect([r.other, r.missing]).toEqual([undefined, undefined]);
  });

  it("puts the other version's wording beside a rule that differs", () => {
    const rows = compared(v2, v1);
    expect(rows.map((r) => r.rule.id)).toEqual(["stage0", "stage1", "rest"]);
    expect(rows[1]?.other).toEqual(byId(v1, "stage1"));
    expect([rows[0]?.other, rows[2]?.other]).toEqual([undefined, undefined]);
  });

  it("lists a rule that only one version has, in the place where it would apply", () => {
    const here = compared(five, v2);
    expect(here.map((r) => [r.rule.id, r.other])).toEqual([
      ["stage0", undefined],
      ["stage1", undefined],
      ["norm", null],
      ["alignment", null],
      ["rest", undefined],
    ]);
    const there = compared(v2, five);
    expect(there.map((r) => [r.rule.id, r.missing === true])).toEqual([
      ["stage0", false],
      ["stage1", false],
      ["norm", true],
      ["alignment", true],
      ["rest", false],
    ]);
  });

  it("sees a difference that is only in the note", () => {
    const more = { ...v2, stage1: { ...stage1(v2), min_clients: 6 } };
    expect(compared(v2, more)[1]?.other?.note?.value).toBe("6");
  });
});
