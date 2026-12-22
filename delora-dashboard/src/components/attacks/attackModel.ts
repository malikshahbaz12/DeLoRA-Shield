/** The attack monitor's rows, derived from GET /runs/{run_id}/attacks. No number is computed here. */
import { CircleHelp, Check, TriangleAlert, X, type LucideIcon } from "lucide-react";

import type { Schemas } from "../../api/client";

export type RunAttacks = Schemas["RunAttacks"];
export type AttackRound = Schemas["AttackRound"];
export type AttackCell = Schemas["AttackCell"];
export type Outcome = NonNullable<AttackCell["attribution_outcome"]>;

const EXCLUDED = new Set<string>(["QUARANTINE", "BLOCK", "REJECT"]);

export interface MatrixRow {
  clientId: string;
  /** The attack this client was made to run, null for an honest client or without ground truth. */
  attack: string | null;
  /** One entry per round, undefined where the client did not take part. */
  cells: (AttackCell | undefined)[];
}

/** Attackers first (only when the ground truth is shown), then clients ever excluded, then by id. */
export function matrixRows(rounds: readonly AttackRound[], showTruth: boolean): MatrixRow[] {
  const byRound = rounds.map((r) => new Map(r.clients.map((c) => [c.client_id, c])));
  const ids = new Set(rounds.flatMap((r) => r.clients.map((c) => c.client_id)));
  const rows = [...ids].map((clientId) => {
    const cells = byRound.map((m) => m.get(clientId));
    const actual = cells.find((c) => c?.actual != null && c.actual !== "honest")?.actual ?? null;
    return { clientId, attack: showTruth ? actual : null, cells };
  });
  const rank = (r: MatrixRow) =>
    r.attack !== null ? 0 : r.cells.some((c) => c && EXCLUDED.has(c.verdict)) ? 1 : 2;
  return rows.sort((a, b) => rank(a) - rank(b) || a.clientId.localeCompare(b.clientId));
}

export const OUTCOMES: Record<Outcome, { label: string; icon: LucideIcon; help: string }> = {
  correct: {
    label: "Correct",
    icon: Check,
    help: "The suspected attack is the one this client was made to run.",
  },
  incorrect: {
    label: "Incorrect",
    icon: X,
    help: "The firewall suspected a different attack from the one this client was made to run.",
  },
  not_identified: {
    label: "Not identified",
    icon: CircleHelp,
    help: "The client was flagged, but its update matched none of the known attack patterns.",
  },
  false_alarm: {
    label: "False alarm",
    icon: TriangleAlert,
    help: "An honest client was flagged, so any suspected attack is wrong.",
  },
};

const ATTACK_LABELS: Record<string, string> = {
  backdoor: "Backdoor",
  noise: "Random noise",
  sign_flip: "Sign flip",
  adaptive_sybil: "Adaptive Sybil backdoor",
};

export function attackLabel(name: string): string {
  return ATTACK_LABELS[name] ?? name;
}

/** Setting names as words, e.g. poison_fraction -> "poison fraction". */
export function settingLabel(key: string): string {
  return key.replaceAll("_", " ");
}
