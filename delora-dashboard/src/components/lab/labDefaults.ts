/**
 * What a quick run starts with. Apart from labForm.ts because the command palette, which every
 * page loads, needs these two and not the form checking library (zod).
 */
import type { Schemas } from "../../api/client";
import type { LabJobRequest } from "../../api/queries";

/**
 * Real LoRA training is the default (decision 2026-12-17); synthetic is a labelled fast preview,
 * used by default only where this host cannot train the configured model (no GPU for TinyLlama).
 * Before capabilities load, real: the API refuses it with a clear problem if it cannot run.
 */
export function defaultMode(caps: Schemas["Capabilities"] | undefined): LabJobRequest["mode"] {
  return caps === undefined || caps.lab.real_available ? "real" : "synthetic";
}

/**
 * The form's starting values and the palette's quick run: a small real backdoor round (the mode is
 * replaced by defaultMode(caps) where the host cannot train). Request defaults, not results.
 */
export const LAB_DEFAULTS: LabJobRequest = {
  mode: "real",
  n_clients: 10,
  attacker_ratio: 0.4,
  dirichlet_alpha: 0.5,
  attack: "backdoor",
  rounds: 2,
  seed: 0,
};
