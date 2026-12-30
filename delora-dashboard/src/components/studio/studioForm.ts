/**
 * Studio node forms (I-30). Every choice and range comes from GET /api/v1/capabilities:
 * attacks (only `implemented` registry attacks, scope lock 7) with each parameter's JSON schema,
 * `studio.limits` (nodes per mode, rounds, sample count, label-skew choices) and Stage 2
 * availability (identity rotation only matters with it). The API validates the same rules again
 * (RosterNode), so the form only saves the user a round trip.
 */
import { z } from "../../lib/zod";

import type { Schemas } from "../../api/client";
import type { NodeBulk, RosterNode } from "../../api/queries";

type Capabilities = Schemas["Capabilities"];
type AttackParam = Schemas["AttackParam"];
type Attack = Schemas["AttackCapability"];

/** Node and ring ids: the API's NODE_ID_PATTERN (delora_client.simulation.roster). */
export const NODE_ID = /^[A-Za-z0-9_-]{1,32}$/;
/** Bulk id prefixes: NodeBulk.id_prefix in the API. */
export const ID_PREFIX = /^[A-Za-z][A-Za-z0-9_]{0,20}$/;

export type Role = RosterNode["designated_role"];
export type ParamValue = string | number | boolean;

/** One attack parameter as the form renders it. */
export interface ParamSpec {
  name: string;
  label: string;
  description: string;
  kind: "integer" | "number" | "string" | "enum" | "boolean";
  options: string[];
  min: number | null;
  max: number | null;
  /** True when min itself is not allowed (JSON schema exclusiveMinimum). */
  exclusiveMin: boolean;
  minLength: number | null;
  maxLength: number | null;
  /** Nullable in the schema: blank means the engine's own default and is not sent. */
  optional: boolean;
  default: ParamValue;
}

function num(v: unknown): number | null {
  return typeof v === "number" ? v : null;
}

export function paramSpec(p: AttackParam): ParamSpec {
  const raw = p as Record<string, unknown>;
  const options = Array.isArray(raw.enum) ? raw.enum.map(String) : [];
  const type = typeof raw.type === "string" ? raw.type : "string";
  const kind: ParamSpec["kind"] =
    options.length > 0
      ? "enum"
      : type === "integer" || type === "number" || type === "boolean"
        ? type
        : "string";
  const fallback: ParamValue = kind === "integer" || kind === "number" ? 0 : (options[0] ?? "");
  const dflt = raw.default;
  const anyOf = Array.isArray(raw.anyOf) ? (raw.anyOf as Record<string, unknown>[]) : [];
  const branch = anyOf.find((b) => b.type !== "null");
  const nullable = anyOf.some((b) => b.type === "null");
  const exclusive = num(raw.exclusiveMinimum ?? branch?.exclusiveMinimum);
  const branchType = typeof branch?.type === "string" ? branch.type : null;
  const kindOf =
    options.length > 0
      ? "enum"
      : branchType === "integer" || branchType === "number"
        ? branchType
        : kind;
  return {
    name: p.name,
    label: p.title ?? p.name,
    description: p.description ?? "",
    kind: kindOf,
    options,
    optional: nullable,
    min: exclusive ?? num(raw.minimum ?? branch?.minimum),
    max: num(raw.maximum ?? branch?.maximum),
    exclusiveMin: exclusive !== null,
    minLength: num(raw.minLength ?? branch?.minLength),
    maxLength: num(raw.maxLength ?? branch?.maxLength),
    default:
      typeof dflt === "string" || typeof dflt === "number" || typeof dflt === "boolean"
        ? dflt
        : nullable
          ? ""
          : fallback,
  };
}

/** Attacks a node may use: implemented registry attacks only. */
export function studioAttacks(caps: Capabilities): Attack[] {
  return caps.attacks.filter((a) => a.implemented);
}

export function attackParams(caps: Capabilities, attack: string | null | undefined): ParamSpec[] {
  return (caps.attacks.find((a) => a.id === attack)?.params ?? []).map(paramSpec);
}

export function defaultParams(specs: readonly ParamSpec[]): Record<string, ParamValue> {
  return Object.fromEntries(specs.map((s) => [s.name, s.default]));
}

/** Parameters the API echoed as null are shown blank (the default). */
function withoutNulls(params: Record<string, unknown> | null | undefined): Record<string, unknown> {
  return Object.fromEntries(Object.entries(params ?? {}).filter(([, v]) => v !== null));
}

/** Why a parameter value is invalid, or null. Values arrive as typed by the user. */
export function paramError(spec: ParamSpec, value: unknown): string | null {
  if (spec.kind === "boolean") return typeof value === "boolean" ? null : "Choose yes or no";
  if (spec.kind === "enum") {
    return typeof value === "string" && spec.options.includes(value)
      ? null
      : `Choose ${spec.options.join(" or ")}`;
  }
  if (spec.kind === "string") {
    const text = typeof value === "string" ? value : "";
    if (spec.minLength !== null && text.length < spec.minLength) return "Required";
    return spec.maxLength !== null && text.length > spec.maxLength
      ? `At most ${String(spec.maxLength)} characters`
      : null;
  }
  if (spec.optional && (value === "" || value === null || value === undefined)) return null;
  const n = typeof value === "number" ? value : Number(value);
  if (value === "" || !Number.isFinite(n)) return "Enter a number";
  if (spec.kind === "integer" && !Number.isInteger(n)) return "Enter a whole number";
  if (spec.min !== null) {
    if (spec.exclusiveMin && n <= spec.min) return `Greater than ${String(spec.min)}`;
    if (!spec.exclusiveMin && n < spec.min) return `At least ${String(spec.min)}`;
  }
  if (spec.max !== null && n > spec.max) return `At most ${String(spec.max)}`;
  return null;
}

/** Typed values for the API (numbers as numbers). */
export function toParams(
  specs: readonly ParamSpec[],
  values: Record<string, unknown>,
): Record<string, ParamValue> {
  const out: Record<string, ParamValue> = {};
  for (const s of specs) {
    const v = values[s.name];
    if (v === undefined) continue;
    // A blank optional parameter is left out: the engine then uses its own default.
    if (s.optional && (v === "" || v === null)) continue;
    out[s.name] =
      s.kind === "integer" || s.kind === "number"
        ? Number(v)
        : s.kind === "boolean"
          ? Boolean(v)
          : typeof v === "string"
            ? v
            : "";
  }
  return out;
}

export interface StudioOptions {
  caps: Capabilities;
  mode: "synthetic" | "real";
  rounds: number;
  /** Ids already in the scenario (a new node must not reuse one). */
  takenIds: readonly string[];
  /** Editing this node: its own id is not "taken". */
  editing?: string | undefined;
}

export function maxNodes(caps: Capabilities, mode: "synthetic" | "real"): number {
  return mode === "real" ? caps.studio.limits.real_nodes : caps.studio.limits.synthetic_nodes;
}

const whole = (label: string) =>
  z.number({ error: `Enter a whole number` }).int(`${label}: a whole number`);

function profileFields(o: StudioOptions) {
  const { sample_count: sc, dirichlet_alpha: alphas } = o.caps.studio.limits;
  return {
    sample_count: whole("Samples")
      .min(sc.min, `At least ${String(sc.min)} samples`)
      .max(sc.max, `At most ${String(sc.max)} samples`),
    data_kind: z.enum(["iid", "dirichlet"]),
    alpha: z.number().refine((v) => alphas.includes(v), `Choose ${alphas.map(String).join(", ")}`),
  };
}

function attackFields(o: StudioOptions) {
  const ids = studioAttacks(o.caps).map((a) => a.id);
  return {
    attack: z.string().refine((v) => ids.includes(v), "Choose an attack"),
    attack_params: z.record(z.string(), z.unknown()),
    start_round: whole("Start round")
      .min(0, "At least 0")
      .max(o.rounds - 1, `Before the last round (${String(o.rounds - 1)})`),
  };
}

function checkParams(
  o: StudioOptions,
  v: { attack: string; attack_params: Record<string, unknown> },
  ctx: z.RefinementCtx,
) {
  for (const spec of attackParams(o.caps, v.attack)) {
    const msg = paramError(spec, v.attack_params[spec.name]);
    if (msg !== null)
      ctx.addIssue({ code: "custom", message: msg, path: ["attack_params", spec.name] });
  }
}

/** One node (add or edit). */
export function nodeFormSchema(o: StudioOptions) {
  const stage2 = o.caps.stages.find((s) => s.id === "stage2")?.available === true;
  // Of any session, not of this scenario: its own number of rounds may still change.
  const last = o.caps.studio.limits.rounds;
  const atMost = `At most ${String(last)}`;
  return z
    .object({
      node_id: z
        .string()
        .regex(NODE_ID, "1–32 letters, digits, - or _")
        .refine((v) => v === o.editing || !o.takenIds.includes(v), "This id is already in use"),
      designated_role: z.enum(["honest", "malicious"]),
      join_round: whole("Join round").min(0, "At least 0").max(last, atMost),
      leave_round: z.number().int().max(last, atMost).nullable(),
      ...profileFields(o),
      attack: z.string(),
      attack_params: z.record(z.string(), z.unknown()),
      ring_id: z.string().refine((v) => v === "" || NODE_ID.test(v), "Letters, digits, - or _"),
      start_round: whole("Start round").min(0, "At least 0").max(last, atMost),
      identity_rotation: z.boolean(),
    })
    .superRefine((v, ctx) => {
      if (v.leave_round !== null && v.leave_round <= v.join_round) {
        ctx.addIssue({ code: "custom", message: "After the join round", path: ["leave_round"] });
      }
      if (v.designated_role !== "malicious") return;
      const a = z.object(attackFields(o)).safeParse(v);
      if (!a.success) {
        for (const issue of a.error.issues) ctx.addIssue({ ...issue, code: "custom" });
        return;
      }
      checkParams(o, v, ctx);
      if (v.identity_rotation && !stage2) {
        ctx.addIssue({
          code: "custom",
          message: "Identity rotation needs Stage 2 (temporal memory), which is not available",
          path: ["identity_rotation"],
        });
      }
    });
}

export type NodeForm = z.infer<ReturnType<typeof nodeFormSchema>>;

export function nodeDefaults(o: StudioOptions, role: Role = "honest", id = ""): NodeForm {
  const first = studioAttacks(o.caps)[0]?.id ?? "";
  return {
    node_id: id,
    designated_role: role,
    join_round: 0,
    leave_round: null,
    sample_count: 200,
    data_kind: "iid",
    alpha: o.caps.studio.limits.dirichlet_alpha[0] ?? 0.5,
    attack: first,
    attack_params: defaultParams(attackParams(o.caps, first)),
    ring_id: "",
    start_round: 0,
    identity_rotation: false,
  };
}

/** A stored node as form values. */
export function nodeToForm(o: StudioOptions, n: RosterNode): NodeForm {
  const p = n.profile;
  const base = nodeDefaults(o, n.designated_role, n.node_id);
  const attack = p?.attack ?? base.attack;
  return {
    ...base,
    join_round: n.join_round,
    leave_round: n.leave_round ?? null,
    sample_count: p?.sample_count ?? base.sample_count,
    data_kind: p?.data_profile?.kind ?? "iid",
    alpha: p?.data_profile?.alpha ?? base.alpha,
    attack,
    attack_params: {
      ...defaultParams(attackParams(o.caps, attack)),
      ...withoutNulls(p?.attack_params),
    },
    ring_id: p?.ring_id ?? "",
    start_round: p?.start_round ?? 0,
    identity_rotation: p?.identity_rotation ?? false,
  };
}

type Profile = NonNullable<RosterNode["profile"]>;

function profileOf(
  o: StudioOptions,
  v: Omit<NodeForm, "node_id" | "join_round" | "leave_round">,
): Profile {
  // alpha is read only for Dirichlet data; IID nodes carry it unused.
  const data_profile = { kind: v.data_kind, alpha: v.alpha };
  if (v.designated_role === "honest") {
    // Honest nodes keep the malicious fields at their defaults (the API rejects anything else).
    return {
      sample_count: v.sample_count,
      data_profile,
      attack: null,
      attack_params: {},
      ring_id: null,
      start_round: 0,
      identity_rotation: false,
    };
  }
  return {
    sample_count: v.sample_count,
    data_profile,
    attack: v.attack,
    attack_params: toParams(attackParams(o.caps, v.attack), v.attack_params),
    ring_id: v.ring_id === "" ? null : v.ring_id,
    start_round: v.start_round,
    identity_rotation: v.identity_rotation,
  };
}

/** Form values as the API's RosterNode. Honest nodes carry no attack fields. */
export function formToNode(o: StudioOptions, v: NodeForm): RosterNode {
  return {
    node_id: v.node_id,
    designated_role: v.designated_role,
    join_round: v.join_round,
    leave_round: v.leave_round,
    profile: profileOf(o, v),
  };
}

// ---------------------------------------------------------------- bulk: honest nodes, Sybil ring

/** Add `count` nodes at once: honest nodes, or a Sybil ring (malicious, one ring id). */
export function bulkFormSchema(o: StudioOptions, role: Role, existing: number) {
  const room = maxNodes(o.caps, o.mode) - existing;
  const minCount = role === "malicious" ? 2 : 1;
  return z
    .object({
      count: whole("Count")
        .min(minCount, role === "malicious" ? "A ring has at least 2 members" : "At least 1")
        .max(Math.max(minCount, room), `At most ${String(room)} more nodes in this scenario`),
      id_prefix: z.string().regex(ID_PREFIX, "A letter, then letters, digits or _"),
      join_round: whole("Join round")
        .min(0, "At least 0")
        .max(o.rounds - 1, "Before the last round"),
      ...profileFields(o),
      ...(role === "malicious"
        ? {
            ...attackFields(o),
            ring_id: z.string().regex(NODE_ID, "1–32 letters, digits, - or _"),
          }
        : {}),
    })
    .superRefine((v, ctx) => {
      if (room < minCount) {
        ctx.addIssue({ code: "custom", message: "The scenario is full", path: ["count"] });
      }
      if (role === "malicious" && "attack" in v) {
        checkParams(o, v as { attack: string; attack_params: Record<string, unknown> }, ctx);
      }
    });
}

export interface BulkForm {
  count: number;
  id_prefix: string;
  join_round: number;
  sample_count: number;
  data_kind: "iid" | "dirichlet";
  alpha: number;
  attack: string;
  attack_params: Record<string, unknown>;
  ring_id: string;
  start_round: number;
}

export function bulkDefaults(o: StudioOptions, role: Role, ringId = "ring-a"): BulkForm {
  const n = nodeDefaults(o, role);
  return {
    count: role === "malicious" ? 8 : 12,
    id_prefix: role === "malicious" ? "sybil" : "node",
    join_round: 0,
    sample_count: n.sample_count,
    data_kind: n.data_kind,
    alpha: n.alpha,
    attack: n.attack,
    attack_params: n.attack_params,
    ring_id: ringId,
    start_round: 0,
  };
}

export function bulkToRequest(o: StudioOptions, role: Role, v: BulkForm): NodeBulk {
  return {
    count: v.count,
    id_prefix: v.id_prefix,
    designated_role: role,
    join_round: v.join_round,
    profile: profileOf(o, {
      ...v,
      designated_role: role,
      identity_rotation: false,
    }),
  };
}

/** A ring id not used yet: ring-a, ring-b, ... */
export function nextRingId(nodes: readonly RosterNode[]): string {
  const used = new Set(nodes.map((n) => n.profile?.ring_id).filter(Boolean));
  for (let i = 0; i < 26; i++) {
    const id = `ring-${String.fromCharCode(97 + i)}`;
    if (!used.has(id)) return id;
  }
  return `ring-${String(used.size + 1)}`;
}

/** The members' attack and parameters of an existing ring, so a new member matches them. */
export function ringTemplate(
  nodes: readonly RosterNode[],
  ringId: string,
): { attack: string; attack_params: Record<string, unknown> } | null {
  const member = nodes.find((n) => n.profile?.ring_id === ringId && n.profile.attack);
  if (!member?.profile?.attack) return null;
  return {
    attack: member.profile.attack,
    attack_params: { ...(member.profile.attack_params ?? {}) },
  };
}
