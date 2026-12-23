/** Policy helpers (I-22): flatten a policy document, compare two and explain their parameters. */
import type { Schemas } from "../../api/client";

export interface PolicyParam {
  path: string;
  value: unknown;
}

export type PolicyDoc = Record<string, unknown>;

export const isSection = (v: unknown): v is PolicyDoc =>
  v !== null && typeof v === "object" && !Array.isArray(v);

const join = (prefix: string, key: string) => (prefix === "" ? key : `${prefix}.${key}`);

/** Nested policy content -> dotted paths, in document order. Arrays stay whole values. */
export function flattenPolicy(content: PolicyDoc, prefix = ""): PolicyParam[] {
  return Object.entries(content).flatMap(([k, v]) => {
    const path = join(prefix, k);
    return isSection(v) ? flattenPolicy(v, path) : [{ path, value: v }];
  });
}

export const INFINITE = { inf: "infinity", "-inf": "-infinity" } as const;

/**
 * A policy as its file has it. JSON has no infinity, so `content` holds null for such a value, the
 * same as for one that is not set, and `infinite` names it.
 */
export function policyDoc(
  { content, infinite }: Pick<Schemas["PolicyDetail"], "content" | "infinite">,
  prefix = "",
): PolicyDoc {
  return Object.fromEntries(
    Object.entries(content).map(([k, v]) => {
      const path = join(prefix, k);
      if (isSection(v)) return [k, policyDoc({ content: v, infinite }, path)];
      const sign = infinite[path];
      return [k, sign === undefined ? v : INFINITE[sign]];
    }),
  );
}

export const policyParams = (detail: Parameters<typeof policyDoc>[0]): PolicyParam[] =>
  flattenPolicy(policyDoc(detail));

export function formatParam(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

/** Paths whose value differs between two flattened policies (missing on one side counts). */
export function changedPaths(a: readonly PolicyParam[], b: readonly PolicyParam[]): Set<string> {
  const mb = new Map(b.map((p) => [p.path, formatParam(p.value)]));
  const ma = new Map(a.map((p) => [p.path, formatParam(p.value)]));
  const out = new Set<string>();
  for (const [k, v] of ma) if (mb.get(k) !== v) out.add(k);
  for (const k of mb.keys()) if (!ma.has(k)) out.add(k);
  return out;
}

/** One line of a comparison; null where that version's file has no such line. */
export interface ComparedParam {
  path: string;
  mine: string | null;
  theirs: string | null;
}

/**
 * Every parameter of either version, once, in the order of the file. The lines whose sides differ
 * are the `changedPaths`. A section that only one version has stands under a line that says so.
 */
export function compareParams(mine: PolicyDoc, theirs: PolicyDoc, prefix = ""): ComparedParam[] {
  const say = (doc: PolicyDoc, key: string) => {
    const v = doc[key];
    if (v === undefined) return null;
    return isSection(v) ? `${String(flattenPolicy(v).length)} values` : formatParam(v);
  };
  return [...new Set([...Object.keys(mine), ...Object.keys(theirs)])].flatMap((key) => {
    const path = join(prefix, key);
    const [a, b] = [mine[key], theirs[key]];
    const line = { path, mine: say(mine, key), theirs: say(theirs, key) };
    if (!isSection(a) && !isSection(b)) return [line];
    const inside = compareParams(isSection(a) ? a : {}, isSection(b) ? b : {}, path);
    const oneSided = line.mine !== null && line.theirs !== null && isSection(a) !== isSection(b);
    return oneSided ? [line, ...inside] : inside;
  });
}

/**
 * Values the engine never reads under the policy's own switches (stage1_spectral.py): the file
 * still holds them, so without a mark they look like thresholds that apply.
 */
export function idleParams(content: PolicyDoc): Set<string> {
  const s = isSection(content.stage1) ? content.stage1 : {};
  const v2 = s.decision_rule === "v2";
  const idle =
    s.enabled === false
      ? Object.keys(s).filter((k) => k !== "enabled")
      : [
          ...(v2 ? ["tau_ratio", "tau_peer", "tau_spectral"] : ["tau_projected_peer"]),
          ...(s.norm_bound === true ? [] : ["tau_norm_z"]),
          ...(s.alignment === true ? [] : ["tau_align_reference", "tau_align_cohort"]),
          // the trimmed mean of a round also serves the attribution of attacks
          ...(s.alignment === true || isSection(content.attribution) ? [] : ["alignment_trim"]),
          ...(typeof s.sketch_dim === "number" ? [] : ["sketch_seed"]),
        ];
  const set = (k: string) => s[k] !== null && s[k] !== undefined;
  return new Set(idle.filter(set).map((k) => `stage1.${k}`));
}

/** What a parameter does, or undefined when nothing is known about it. */
export function paramHelp(path: string): string | undefined {
  if (path.startsWith("attribution.scales."))
    return "Normal spread of this feature among honest clients; margins are counted in it.";
  return PARAM_HELP[path];
}

export const PARAM_HELP: Record<string, string> = {
  version: "Policy version recorded in every audit record it decides.",
  model: "Base model the adapters must match.",
  lora_r: "LoRA rank the adapters must have.",
  "stage0.allowed_extensions": "File extensions Stage 0 accepts (safetensors only, ADR-004).",
  "stage0.max_file_bytes": "Larger files are rejected before parsing, in bytes.",
  "stage0.allowed_dtypes": "safetensors dtype codes Stage 0 accepts.",
  "stage0.require_declared_hash":
    "Reject a file whose sha256 is missing from or differs from the manifest.",
  "stage1.enabled": "When false, Stage 1 passes every update (ALLOW).",
  "stage1.representation":
    "factors: the A and B factor updates concatenated; product: the per-layer weight update.",
  "stage1.centring": "Centring applied before the round-level spectrum.",
  "stage1.top_k": "Eigenvectors used by the spectral score.",
  "stage1.peer_neighbours": "m nearest peers in the peer score.",
  "stage1.w_spectral": "Weight of the spectral score in the combined score (ranking only).",
  "stage1.w_peer": "Weight of the peer score in the combined score (ranking only).",
  "stage1.tau_ratio":
    "Round trigger: the largest eigenvalue's share of the total above this (decision rule v1).",
  "stage1.tau_peer":
    "Client rule: peer score above this (null-calibrated, ADR-010; decision rule v1).",
  "stage1.tau_spectral":
    "Client rule: spectral score above this (null-calibrated; decision rule v1).",
  "stage1.min_clients": "With fewer validated updates than this, Stage 1 is skipped.",
  "stage1.decision_rule":
    "v1: round spike and peer and spectral rules (ADR-010); v2: label-skew-projected peer score above its threshold (ADR-012).",
  "stage1.tau_projected_peer":
    "v2 client rule: peer score after projecting out the coordinator's class directions above this (null-calibrated, ADR-012).",
  "stage1.norm_bound":
    "Also quarantine an update that is much larger than the round's typical update (ADR-021).",
  "stage1.tau_norm_z": "Norm bound: robust z of the update's size above this (null-calibrated).",
  "stage1.alignment":
    "Also quarantine an update that points away from the reference training or from the other clients (ADR-021).",
  "stage1.tau_align_reference":
    "Alignment check: cosine to the coordinator's class references below this (null-calibrated).",
  "stage1.tau_align_cohort":
    "Alignment check: cosine to the trimmed mean of the other clients below this (null-calibrated).",
  "stage1.alignment_trim": "Share trimmed from each end for that trimmed mean.",
  "stage1.sketch_dim":
    "Size of a seeded random projection for very large adapters; empty: every value is used.",
  "stage1.sketch_seed": "Seed of that projection.",
  attribution:
    "Rules that name the suspected attack of a flagged client; empty: this policy has none. They never change a verdict (ADR-017).",
  "attribution.noise_norm_z": "Random noise: the update's size (robust z) is above this.",
  "attribution.noise_eff_rank": "Random noise: the update's effective rank is above this.",
  "attribution.noise_cos_abs":
    "Random noise: the cosine to the reference is closer to zero than this.",
  "attribution.flip_cos_reference": "Sign flip: the cosine to the reference is below this.",
  "attribution.flip_cos_trimmed": "Sign flip: the cosine to the trimmed mean is below this.",
  "attribution.flip_norm_abs_z": "Sign flip: the update has a normal size, robust z below this.",
  "attribution.backdoor_eff_rank": "Backdoor: the effective rank is below this.",
  "attribution.backdoor_projected_peer": "Backdoor: the projected peer score is above this.",
  "attribution.backdoor_concentration":
    "Backdoor: one class holds more than this share of the update.",
  "attribution.ring_cos":
    "Two clients are linked when their projected updates are closer than this; linked clients form a ring.",
  "attribution.top_layers": "Layers reported, the largest share first.",
  "attribution.fitted_on": "The development data and procedure these values came from.",
  stage2: "Temporal memory and blocking; empty: this policy has no Stage 2.",
  "stage2.beta": "How slowly the memory of a client's direction changes.",
  "stage2.k": "Rounds in a row before a block, and the length of the probation of a new client.",
  "stage2.tau_persist": "Persistence above this counts as the same direction again.",
  "stage2.fitted_on": "The development data and procedure these values came from.",
};
