/**
 * Detection Lab form schema (I-21). Mirrors the API's LabJobRequest validation
 * (delora-api lab/models.py) so a request the form accepts is one the API accepts.
 */
import { z } from "zod";

export const ALPHAS = [0.1, 0.5, 1.0] as const;
export const RATIOS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] as const;
export const ATTACKS = ["backdoor", "noise", "sign_flip"] as const;

export const ATTACK_LABEL: Record<(typeof ATTACKS)[number], string> = {
  backdoor: "Backdoor (Sybil ring, targeted)",
  noise: "Noise (untargeted)",
  sign_flip: "Sign flip (untargeted)",
};

export const labFormSchema = z.object({
  mode: z.enum(["synthetic", "real"]),
  n_clients: z
    .number({ error: "Enter a whole number" })
    .int("Enter a whole number")
    .min(5, "At least 5 clients")
    .max(20, "At most 20 clients"),
  attacker_ratio: z
    .number()
    .refine((v) => RATIOS.some((r) => Math.abs(r - v) < 1e-9), "Choose 0.1 to 0.6 in steps of 0.1"),
  dirichlet_alpha: z
    .number()
    .refine((v) => ALPHAS.some((a) => Math.abs(a - v) < 1e-9), "Choose 0.1, 0.5 or 1.0"),
  attack: z.enum(ATTACKS),
  rounds: z
    .number({ error: "Enter a whole number" })
    .int("Enter a whole number")
    .min(1, "At least 1 round")
    .max(5, "At most 5 rounds"),
  seed: z
    .number({ error: "Enter a whole number" })
    .int("Enter a whole number")
    .min(0, "Seed must be 0 or more")
    .max(2 ** 31 - 1, "Seed is too large"),
});

export type LabForm = z.infer<typeof labFormSchema>;

export const LAB_DEFAULTS: LabForm = {
  mode: "synthetic",
  n_clients: 10,
  attacker_ratio: 0.4,
  dirichlet_alpha: 0.5,
  attack: "backdoor",
  rounds: 2,
  seed: 0,
};
