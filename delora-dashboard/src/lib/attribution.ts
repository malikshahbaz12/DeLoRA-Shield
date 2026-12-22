/**
 * Suspected attack of a flagged client (FR-14, ADR-017) in plain words. It is the engine's
 * hypothesis: it never changes a verdict, and every label says "-like" or "unknown".
 */
import type { ClientRow } from "../api/client";

export type Attribution = NonNullable<ClientRow["attribution"]>;

const PAYLOADS: Record<Attribution["payload"], { label: string; help: string }> = {
  backdoor_like: {
    label: "Backdoor-like",
    help: "The update looks like training on poisoned samples: a hidden trigger that forces one answer.",
  },
  noise_like: {
    label: "Noise-like",
    help: "The update looks like random noise rather than training.",
  },
  sign_flip_like: {
    label: "Sign-flip-like",
    help: "The update looks like honest training turned around, which undoes learning.",
  },
  unknown: {
    label: "Unknown",
    help: "The firewall flagged this client, but the update matches none of the known attack patterns.",
  },
};

/** For a named attack: the lead over the next one. For unknown: the distance to the nearest. */
export const CONFIDENCE_HELP =
  "How clearly the attribution rules decided: a margin between rule scores, not a probability.";

export function payloadInfo(a: Attribution): { label: string; help: string } {
  return PAYLOADS[a.payload];
}

export function coordinationText(a: Attribution): string {
  return a.coordination === "ring" ? `ring of ${String(a.ring_size)}` : "acting alone";
}
