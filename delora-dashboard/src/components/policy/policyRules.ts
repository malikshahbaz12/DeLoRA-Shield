/**
 * A policy as the rules it applies, in the order the firewall applies them, built only from the
 * policy document: every threshold in a rule is the value of the parameter named in `path`.
 * The wording follows the engine (stage0_validate, stage1_spectral, stage2_temporal); nothing here
 * decides anything.
 */
import { formatBytes, formatCount, formatScore } from "../../lib/format";
import type { Verdict } from "../../lib/verdicts";
import { formatParam, INFINITE, isSection, type PolicyDoc } from "./policyParams";

export interface RuleCondition {
  /** Words before the value, e.g. "Projected peer score above". */
  text: string;
  value?: string;
  /** Words after the value. */
  after?: string;
  /** The parameter the value comes from, e.g. "stage1.tau_projected_peer". */
  path?: string;
  /** No value a round or a client can have is beyond this threshold. */
  closed?: boolean;
}

export interface PolicyRule {
  id: string;
  stage: string;
  when: RuleCondition[];
  /** Whether one condition is enough or all must hold. */
  join: "or" | "and";
  verdict: Verdict;
  note?: RuleCondition;
  /** The rule can never apply: a policy that only measures sets its thresholds so. */
  never?: boolean;
}

const section = (content: PolicyDoc, key: string): PolicyDoc | null => {
  const v = content[key];
  return isSection(v) ? v : null;
};

const NOT_FITTED = "a value that is not fitted yet";

interface Threshold {
  text: string;
  side: "above" | "below";
  /** A share: it is never above 1. */
  share?: boolean;
  prefix?: string;
}

/** "Peer score above 0.572", or that the threshold has no value yet. */
function bound(doc: PolicyDoc, key: string, t: Threshold): RuleCondition {
  const v = doc[key];
  const endless = t.side === "above" ? INFINITE.inf : INFINITE["-inf"];
  const closed = v === endless || (t.share === true && typeof v === "number" && v >= 1);
  return {
    text: `${t.text} ${t.side}`,
    value: typeof v === "number" ? formatScore(v) : typeof v === "string" ? v : NOT_FITTED,
    path: `${t.prefix ?? "stage1"}.${key}`,
    ...(closed ? { closed } : {}),
  };
}

/** A rule is never met when one of its conditions cannot be, or every one of its ways in. */
function rule(r: Omit<PolicyRule, "never">): PolicyRule {
  const closed = (c: RuleCondition) => c.closed === true;
  const never = r.join === "and" ? r.when.some(closed) : r.when.every(closed);
  return never ? { ...r, never } : r;
}

function stage0Rule(s: PolicyDoc): PolicyRule {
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

function stage1Rules(s: PolicyDoc): PolicyRule[] {
  if (s.enabled === false) return [];
  const note: RuleCondition = {
    text: "Skipped with fewer than",
    value: formatCount(typeof s.min_clients === "number" ? s.min_clients : null),
    after: "valid updates.",
    path: "stage1.min_clients",
  };
  const out = [
    rule({
      id: "stage1",
      stage: "Stage 1",
      when:
        s.decision_rule === "v2"
          ? [bound(s, "tau_projected_peer", { text: "Projected peer score", side: "above" })]
          : [
              bound(s, "tau_ratio", {
                text: "Spectral ratio of the round",
                side: "above",
                share: true,
              }),
              bound(s, "tau_peer", { text: "peer score", side: "above" }),
              bound(s, "tau_spectral", { text: "spectral score", side: "above", share: true }),
            ],
      join: "and",
      verdict: "QUARANTINE",
      note,
    }),
  ];
  if (s.norm_bound === true) {
    out.push(
      rule({
        id: "norm",
        stage: "Stage 1",
        when: [bound(s, "tau_norm_z", { text: "Update size (robust z)", side: "above" })],
        join: "and",
        verdict: "QUARANTINE",
      }),
    );
  }
  if (s.alignment === true) {
    out.push(
      rule({
        id: "alignment",
        stage: "Stage 1",
        when: [
          bound(s, "tau_align_reference", {
            text: "Alignment with the reference training",
            side: "below",
          }),
          bound(s, "tau_align_cohort", { text: "alignment with the other clients", side: "below" }),
        ],
        join: "or",
        verdict: "QUARANTINE",
      }),
    );
  }
  return out;
}

function stage2Rules(s: PolicyDoc): PolicyRule[] {
  const rounds = formatCount(typeof s.k === "number" ? s.k : null);
  return [
    {
      id: "persistent",
      stage: "Stage 2",
      when: [
        { text: "Quarantined by Stage 1 in this round" },
        bound(s, "tau_persist", { text: "persistence", side: "above", prefix: "stage2" }),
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

/** Give it a `policyDoc`: in the API's own `content` an infinite threshold looks like none. */
export function policyRules(content: PolicyDoc): PolicyRule[] {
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

export interface ComparedRule {
  rule: PolicyRule;
  /** What the other version says in its place, where that is something else; null: it has no such rule. */
  other?: PolicyRule | null;
  /** Only the other version has this rule. */
  missing?: boolean;
}

/** The rules of a version beside those of another, in the order in which the firewall applies them. */
export function compareRules(
  mine: readonly PolicyRule[],
  theirs: readonly PolicyRule[],
): ComparedRule[] {
  const own = new Set(mine.map((r) => r.id));
  const rows: ComparedRule[] = mine.map((r) => {
    const other = theirs.find((t) => t.id === r.id) ?? null;
    return JSON.stringify(other) === JSON.stringify(r) ? { rule: r } : { rule: r, other };
  });
  theirs.forEach((r, i) => {
    if (own.has(r.id)) return;
    const before = rows.findIndex((row) => row.rule.id === theirs[i - 1]?.id);
    rows.splice(before + 1, 0, { rule: r, missing: true });
  });
  return rows;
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
