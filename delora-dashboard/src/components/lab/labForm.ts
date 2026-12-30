/**
 * Detection Lab form schema (I-21, I-27). Every limit and choice comes from
 * GET /api/v1/capabilities (`lab.limits`, `lab.modes`, `lab.attacks`, attack labels), which the API
 * derives from its own LabJobRequest validation, so a request the form accepts is one the API
 * accepts and nothing here is hardcoded.
 */
import { z } from "../../lib/zod";

import type { Schemas } from "../../api/client";
import type { LabJobRequest } from "../../api/queries";
import { defaultMode } from "./labDefaults";

export { defaultMode, LAB_DEFAULTS } from "./labDefaults";

type Capabilities = Schemas["Capabilities"];
type Range = Schemas["Range"];

/** The choices the form offers, read from capabilities. */
export interface LabOptions {
  modes: LabJobRequest["mode"][];
  /** real when this host can train the configured model, else synthetic (fast preview). */
  defaultMode: LabJobRequest["mode"];
  /** The registry model real runs train (DELORA_LAB_REAL_CONFIG). */
  realModel: string;
  attacks: { value: LabJobRequest["attack"]; label: string }[];
  ratios: number[];
  alphas: number[];
  limits: Schemas["LabLimits"];
}

const EPS = 1e-9;
const isIn = (list: readonly number[], v: number) => list.some((x) => Math.abs(x - v) < EPS);

/** min, min + step, ... max (rounded to the step's precision so 0.1 * 3 prints as 0.3). */
export function steps(range: Range): number[] {
  if (range.step === null || range.step === undefined || range.step <= 0) return [range.min];
  const decimals = (String(range.step).split(".")[1] ?? "").length;
  const out: number[] = [];
  for (let v = range.min; v <= range.max + EPS; v += range.step) {
    out.push(Number(v.toFixed(decimals)));
  }
  return out;
}

export function labOptions(caps: Capabilities): LabOptions {
  const known = new Map(caps.attacks.map((a) => [a.id, a]));
  return {
    modes: caps.lab.modes,
    defaultMode: defaultMode(caps),
    realModel: caps.lab.real_model,
    attacks: caps.lab.attacks.map((id) => ({
      value: id as LabJobRequest["attack"],
      label: known.get(id)?.label ?? id,
    })),
    ratios: steps(caps.lab.limits.attacker_ratio),
    alphas: caps.lab.limits.dirichlet_alpha,
    limits: caps.lab.limits,
  };
}

const list = (xs: readonly (string | number)[]) =>
  xs.length <= 2
    ? xs.map(String).join(" or ")
    : `${xs.slice(0, -1).map(String).join(", ")} or ${String(xs[xs.length - 1])}`;

function whole(range: Range, noun: string) {
  return z
    .number({ error: "Enter a whole number" })
    .int("Enter a whole number")
    .min(range.min, `At least ${String(range.min)} ${noun}`)
    .max(range.max, `At most ${String(range.max)} ${noun}`);
}

export function labFormSchema(options: LabOptions) {
  const { limits, ratios, alphas, modes, attacks } = options;
  const attackIds: string[] = attacks.map((a) => a.value);
  return z.object({
    mode: z.custom<LabJobRequest["mode"]>(
      (v) => typeof v === "string" && (modes as string[]).includes(v),
      `Choose ${list(modes)}`,
    ),
    n_clients: whole(limits.n_clients, "clients"),
    attacker_ratio: z
      .number()
      .refine(
        (v) => isIn(ratios, v),
        `Choose ${String(limits.attacker_ratio.min)} to ${String(limits.attacker_ratio.max)} in steps of ${String(limits.attacker_ratio.step)}`,
      ),
    dirichlet_alpha: z.number().refine((v) => isIn(alphas, v), `Choose ${list(alphas)}`),
    attack: z.custom<LabJobRequest["attack"]>(
      (v) => typeof v === "string" && attackIds.includes(v),
      `Choose ${list(attackIds)}`,
    ),
    rounds: whole(limits.rounds, "rounds"),
    seed: z
      .number({ error: "Enter a whole number" })
      .int("Enter a whole number")
      .min(limits.seed.min, `Seed must be ${String(limits.seed.min)} or more`)
      .max(limits.seed.max, "Seed is too large"),
  });
}

export type LabForm = z.infer<ReturnType<typeof labFormSchema>>;

/** "5 to 20" */
export const rangeHint = (r: Range) => `${String(r.min)} to ${String(r.max)}`;

/** Alpha choices: the lowest is the most skewed, 1.0 and above is near IID. */
export function alphaLabel(a: number, alphas: readonly number[]): string {
  const text = Number.isInteger(a) ? a.toFixed(1) : String(a);
  if (a === Math.min(...alphas)) return `${text} (high skew)`;
  if (a >= 1) return `${text} (near IID)`;
  return text;
}
