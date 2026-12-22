/**
 * A policy as the rules it applies, in the order the firewall applies them, built only from the
 * policy document: every threshold in a rule is the value of the parameter named in `path`.
 * The wording follows the engine (stage0_validate, stage1_spectral, stage2_temporal); nothing here
 * decides anything.
 */
import { formatBytes, formatCount, formatScore } from "../../lib/format";
import type { Verdict } from "../../lib/verdicts";
import { formatParam } from "./policyParams";

export interface RuleCondition {
  /** Words before the value, e.g. "Projected peer score above". */
  text: string;
  value?: string;
  /** Words after the value. */
  after?: string;
  /** The parameter the value comes from, e.g. "stage1.tau_projected_peer". */
  path?: string;
}

export interface PolicyRule {
  id: string;
  stage: string;
  when: RuleCondition[];
  /** Whether one condition is enough or all must hold. */
  join: "or" | "and";
  verdict: Verdict;
  note?: RuleCondition;
}

type Doc = Record<string, unknown>;

const section = (content: Doc, key: string): Doc | null => {
  const v = content[key];
  return v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Doc) : null;
};

const NOT_FITTED = "a value that is not fitted yet";

/** "Peer score above 0.572", or that the threshold has no value yet. */
function bound(doc: Doc, key: string, text: string, prefix = "stage1"): RuleCondition {
  const v = doc[key];
  return {
    text,
    value: typeof v === "number" ? formatScore(v) : NOT_FITTED,
    path: `${prefix}.${key}`,
  };
}

function stage0Rule(s: Doc): PolicyRule {
  const when: RuleCondition[] = [
    {
      text: "File type other than",
      value: formatParam(s.allowed_extensions),
      path: "stage0.allowed_extensions",
    },
    {
      text: "larger than",
      value: formatBytes(typeof s.max_file_bytes === "number" ? s.max_file_bytes : null),
      path: "stage0.max_file_bytes",
    },
    {
      text: "number type other than",
      value: formatParam(s.allowed_dtypes),
      path: "stage0.allowed_dtypes",
    },
  ];
  if (s.require_declared_hash === true)
    when.push({ text: "hash missing or different from the declared one" });
  when.push({ text: "names, shapes or values that do not fit the round" });
  return { id: "stage0", stage: "Stage 0", when, join: "or", verdict: "REJECT" };
}

function stage1Rules(s: Doc): PolicyRule[] {
  if (s.enabled === false) return [];
  const note: RuleCondition = {
    text: "Skipped with fewer than",
    value: formatCount(typeof s.min_clients === "number" ? s.min_clients : null),
    after: "valid updates.",
    path: "stage1.min_clients",
  };
  const main: PolicyRule =
    s.decision_rule === "v2"
      ? {
          id: "stage1",
          stage: "Stage 1",
          when: [bound(s, "tau_projected_peer", "Projected peer score above")],
          join: "and",
          verdict: "QUARANTINE",
          note,
        }
      : {
          id: "stage1",
          stage: "Stage 1",
          when: [
            bound(s, "tau_ratio", "Spectral ratio of the round above"),
            bound(s, "tau_peer", "peer score above"),
            bound(s, "tau_spectral", "spectral score above"),
          ],
          join: "and",
          verdict: "QUARANTINE",
          note,
        };
  const out = [main];
  if (s.norm_bound === true) {
    out.push({
      id: "norm",
      stage: "Stage 1",
      when: [bound(s, "tau_norm_z", "Update size (robust z) above")],
      join: "and",
      verdict: "QUARANTINE",
    });
  }
  if (s.alignment === true) {
    out.push({
      id: "alignment",
      stage: "Stage 1",
      when: [
        bound(s, "tau_align_reference", "Alignment with the reference training below"),
        bound(s, "tau_align_cohort", "alignment with the other clients below"),
      ],
      join: "or",
      verdict: "QUARANTINE",
    });
  }
  return out;
}

function stage2Rules(s: Doc): PolicyRule[] {
  const rounds = formatCount(typeof s.k === "number" ? s.k : null);
  return [
    {
      id: "persistent",
      stage: "Stage 2",
      when: [
        { text: "Quarantined by Stage 1 in this round" },
        bound(s, "tau_persist", "persistence above", "stage2"),
        { text: "for", value: rounds, after: "rounds in a row", path: "stage2.k" },
      ],
      join: "and",
      verdict: "BLOCK",
    },
    {
      id: "probation",
      stage: "Stage 2",
      when: [
        {
          text: "Joined after the first round and seen in fewer than",
          value: rounds,
          after: "rounds",
          path: "stage2.k",
        },
      ],
      join: "and",
      verdict: "QUARANTINE",
    },
  ];
}

export function policyRules(content: Doc): PolicyRule[] {
  const stage0 = section(content, "stage0");
  const stage1 = section(content, "stage1");
  const stage2 = section(content, "stage2");
  return [
    ...(stage0 ? [stage0Rule(stage0)] : []),
    ...(stage1 ? stage1Rules(stage1) : []),
    ...(stage2 ? stage2Rules(stage2) : []),
    { id: "rest", stage: "", when: [{ text: "None of these" }], join: "and", verdict: "ALLOW" },
  ];
}

const GROUPS: Record<string, string> = {
  stage0: "Stage 0, validation",
  stage1: "Stage 1, spectral",
  stage2: "Stage 2, temporal",
  attribution: "Attack attribution",
};

/** The heading a parameter stands under. */
export function paramGroup(path: string): string {
  return GROUPS[path.split(".", 1)[0] ?? ""] ?? "General";
}
