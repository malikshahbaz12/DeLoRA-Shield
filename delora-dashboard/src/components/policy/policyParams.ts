/** Policy helpers (I-22): flatten a policy document and explain its parameters. */

export interface PolicyParam {
  path: string;
  value: unknown;
}

/** Nested policy content -> dotted paths, in document order. Arrays stay whole values. */
export function flattenPolicy(content: Record<string, unknown>, prefix = ""): PolicyParam[] {
  return Object.entries(content).flatMap(([k, v]) => {
    const path = prefix === "" ? k : `${prefix}.${k}`;
    return v !== null && typeof v === "object" && !Array.isArray(v)
      ? flattenPolicy(v as Record<string, unknown>, path)
      : [{ path, value: v }];
  });
}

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
