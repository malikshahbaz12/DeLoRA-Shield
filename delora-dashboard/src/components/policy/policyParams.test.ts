import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import {
  changedPaths,
  compareParams,
  flattenPolicy,
  formatParam,
  idleParams,
  policyDoc,
  policyParams,
} from "./policyParams";

type Detail = Schemas["PolicyDetail"];
type Doc = Record<string, unknown>;

const VERSIONS = ["0.0.2", "0.2.0", "0.3.0", "0.5.0", "0.6.0"] as const;
const policy = (version: (typeof VERSIONS)[number]) => body(`policy-${version}`) as Detail;
const valueOf = (detail: Detail, path: string) =>
  policyParams(detail).find((p) => p.path === path)?.value;
const compared = (a: Detail, b: Detail) => compareParams(policyDoc(a), policyDoc(b));

describe("policyParams", () => {
  it("writes out a value that is infinite, for which JSON has no number", () => {
    const measuring = policy("0.6.0");
    expect((measuring.content.stage1 as Doc).tau_projected_peer).toBeNull();
    expect(valueOf(measuring, "stage1.tau_projected_peer")).toBe("infinity");
    expect(valueOf(measuring, "stage1.tau_align_cohort")).toBe("-infinity");
  });

  it("changes nothing in a policy without one, nor in the answer it was given", () => {
    const detail = policy("0.3.0");
    expect(policyParams(detail)).toEqual(flattenPolicy(detail.content));
    const before = structuredClone(policy("0.6.0"));
    policyDoc(policy("0.6.0"));
    expect(policy("0.6.0")).toEqual(before);
  });

  it("tells infinite from not set when two versions are compared", () => {
    const [none, measuring] = [policy("0.3.0"), policy("0.6.0")];
    expect((none.content.stage1 as Doc).tau_norm_z).toBeNull();
    const diff = changedPaths(policyParams(none), policyParams(measuring));
    expect(diff).toContain("stage1.tau_norm_z");
  });
});

describe("compareParams", () => {
  it("lists every parameter of both versions once, and marks exactly the changed paths", () => {
    for (const a of VERSIONS) {
      for (const b of VERSIONS) {
        const [mine, theirs] = [policyParams(policy(a)), policyParams(policy(b))];
        const rows = compared(policy(a), policy(b));
        const paths = rows.map((r) => r.path);
        expect(new Set(paths), `${a} with ${b}`).toEqual(
          new Set([...mine, ...theirs].map((p) => p.path)),
        );
        expect(paths).toHaveLength(new Set(paths).size);
        const differs = rows.filter((r) => r.mine !== r.theirs).map((r) => r.path);
        expect(new Set(differs), `${a} with ${b}`).toEqual(changedPaths(mine, theirs));
      }
    }
  });

  it("keeps the order of the file, a section under the line that says it is there", () => {
    const own = flattenPolicy(policyDoc(policy("0.5.0")).attribution as Doc).length;
    const rows = compared(policy("0.5.0"), policy("0.3.0"));
    const at = rows.findIndex((r) => r.path === "attribution");
    expect(rows[at]).toEqual({
      path: "attribution",
      mine: `${String(own)} values`,
      theirs: formatParam(null),
    });
    expect(rows[at - 1]?.path).toBe("stage1.sketch_seed");
    // a value that is not set, and one that the other file has no line for
    expect((policy("0.5.0").content.attribution as Doc).noise_norm_z).toBeNull();
    expect(rows[at + 1]).toEqual({
      path: "attribution.noise_norm_z",
      mine: formatParam(null),
      theirs: null,
    });
    expect(rows.at(-1)?.path).toBe("stage2");
    // read the other way round, the same lines with their values swapped
    expect(compared(policy("0.3.0"), policy("0.5.0"))).toEqual(
      rows.map((r) => ({ path: r.path, mine: r.theirs, theirs: r.mine })),
    );
  });
});

describe("idleParams", () => {
  const idle = (stage1: Doc, attribution: Doc | null = null) => [
    ...idleParams({ stage1, attribution }),
  ];
  const stage1 = policy("0.3.0").content.stage1 as Doc;

  it("names the values the decision rule does not read", () => {
    expect([...idleParams(policy("0.3.0").content)]).toEqual([
      "stage1.tau_ratio",
      "stage1.tau_peer",
      "stage1.tau_spectral",
      "stage1.alignment_trim",
      "stage1.sketch_seed",
    ]);
    expect([...idleParams(policy("0.2.0").content)]).toEqual([
      "stage1.tau_projected_peer",
      "stage1.alignment_trim",
      "stage1.sketch_seed",
    ]);
  });

  it("follows each switch of the policy", () => {
    const thresholds = ["stage1.tau_ratio", "stage1.tau_peer", "stage1.tau_spectral"];
    expect(idle({ ...stage1, sketch_dim: 4096, alignment: true, tau_align_cohort: -0.2 })).toEqual(
      thresholds,
    );
    // the trimmed mean of the round is also what an attack is attributed by
    expect(idle({ ...stage1, sketch_dim: 4096 }, { ring_cos: 0.14 })).toEqual(thresholds);
    expect(idle({ ...stage1, tau_norm_z: 2.3 })).toContain("stage1.tau_norm_z");
    expect(idle({ ...stage1, norm_bound: true, tau_norm_z: 2.3 })).not.toContain(
      "stage1.tau_norm_z",
    );
  });

  it("is all of Stage 1 when the stage is switched off", () => {
    const off = idle({ ...stage1, enabled: false });
    expect(off).not.toContain("stage1.enabled");
    expect(off).toEqual(
      expect.arrayContaining(["stage1.tau_projected_peer", "stage1.min_clients", "stage1.top_k"]),
    );
  });

  it("leaves out what has no value: there is nothing to mislead", () => {
    expect(stage1.tau_align_reference).toBeNull();
    expect(idle(stage1)).not.toContain("stage1.tau_align_reference");
  });
});
