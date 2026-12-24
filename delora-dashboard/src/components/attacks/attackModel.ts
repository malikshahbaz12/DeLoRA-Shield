/**
 * What the attack monitor draws, derived from GET /runs/{run_id}/attacks: the rows of the matrix,
 * the width of its columns, the place of a client in the traces, and the sentences. Every rate and
 * every score is the API's; nothing is measured here.
 */
import { CircleHelp, Check, TriangleAlert, X, type LucideIcon } from "lucide-react";

import type { Schemas } from "../../api/client";
import { formatCount, formatScore } from "../../lib/format";
import { axisFor, type Axis } from "../charts/plot";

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

export { attackLabel } from "../../lib/attackNames";

/** Setting names as words, e.g. poison_fraction -> "poison fraction". */
export function settingLabel(key: string): string {
  return key.replaceAll("_", " ");
}

/** What a cell of the matrix can say in its width. */
export type CellForm = "ruler" | "word" | "score" | "icon";

export interface MatrixLayout {
  /** Width of the first column, with the clients. */
  client: number;
  /** Width of each round's column. */
  round: number;
  /** Width of the last column, with the scores of the shown round; 0 when the cells have them. */
  scores: number;
  form: CellForm;
}

/** The narrowest column in which a form can be read. */
const FORM_PX: Record<CellForm, number> = { ruler: 208, word: 116, score: 64, icon: 26 };
const SCORES_PX = 208;

/**
 * The columns of `rounds` rounds in `width` px. Few rounds get wide columns that show each score on
 * a ruler; with more rounds a cell says less, so that a whole run of 20 rounds stands side by side.
 */
export function matrixLayout(width: number, rounds: number, scored: boolean): MatrixLayout {
  const client = width >= 520 ? 232 : 148;
  const room = width - client;
  const n = Math.max(1, rounds);
  if (room / n >= FORM_PX.ruler) return { client, round: room / n, scores: 0, form: "ruler" };
  const scores = scored ? SCORES_PX : 0;
  // On a phone the rounds come first; the scores are reached by scrolling sideways.
  const beside = room - scores >= n * FORM_PX.icon;
  const round = Math.max(FORM_PX.icon, (beside ? room - scores : room) / n);
  const form = round >= FORM_PX.word ? "word" : scored && round >= FORM_PX.score ? "score" : "icon";
  return { client, round, scores, form };
}

/**
 * One place per client for the whole run, in the order of the ids: a client that joins later leaves
 * its place empty until then. The order must not say who attacked, so it never depends on it.
 */
export function tapePlaces(rounds: readonly AttackRound[]): ReadonlyMap<string, number> {
  const ids = [...new Set(rounds.flatMap((r) => r.clients.map((c) => c.client_id)))];
  ids.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  return new Map(ids.map((id, i) => [id, i]));
}

/** The round's threshold, when it is on the clients' own score and not on the whole round. */
export function scoreThreshold(round: AttackRound): number | null {
  return round.threshold !== null && round.threshold.statistic === round.score_key
    ? round.threshold.value
    : null;
}

/** The score the run's verdicts rest on, and one scale for all its rounds. */
export interface RunScore {
  key: string;
  /** Whether the threshold is compared with this score. */
  perClient: boolean;
  axis: Axis;
  /** The end of the rulers: the highest score or threshold of the run. */
  max: number;
}

export function runScore(rounds: readonly AttackRound[]): RunScore | null {
  const key = rounds.findLast((r) => r.score_key !== null)?.score_key;
  if (key === undefined || key === null) return null;
  const own = rounds.filter((r) => r.score_key === key);
  const scores = own.flatMap((r) => r.clients.flatMap((c) => (c.score === null ? [] : [c.score])));
  const thresholds = own.flatMap((r) => scoreThreshold(r) ?? []);
  return {
    key,
    perClient: thresholds.length > 0,
    axis: axisFor([...scores, ...thresholds], { count: 3 }),
    max: Math.max(...scores, ...thresholds),
  };
}

const flagged = (c: AttackCell) => c.verdict === "QUARANTINE" || c.verdict === "BLOCK";

/** The clients the firewall quarantined or blocked. */
export function flaggedIn(round: AttackRound): AttackCell[] {
  return round.clients.filter(flagged);
}

export function firstFlagged(rounds: readonly AttackRound[]): AttackRound | undefined {
  return rounds.find((r) => r.clients.some(flagged));
}

/** The client that scored highest in a round. */
export function highestScore(round: AttackRound): AttackCell | undefined {
  return round.clients
    .filter((c) => c.score !== null)
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))[0];
}

export interface StakeRow {
  client: string;
  /** What it really did; null while the ground truth is hidden, or without one. */
  actual: string | null;
  /** DLORA, as the API writes it; null when it kept its stake. */
  lost: string | null;
}

/**
 * Who lost stake on the chain. With the ground truth shown the attackers that kept theirs stand
 * there too: a slash needs the verdict Blocked, and Quarantined costs nothing.
 */
export function stakeRows(data: RunAttacks, showTruth: boolean): StakeRow[] {
  const lost = data.stake?.lost ?? {};
  const actual = new Map<string, string>();
  if (showTruth) {
    for (const c of data.rounds.flatMap((r) => r.clients)) {
      // One that attacks later is honest at first: the attack is what it is remembered for.
      if (c.actual !== null && (c.actual !== "honest" || !actual.has(c.client_id)))
        actual.set(c.client_id, c.actual);
    }
  }
  const attackers = [...actual].filter(([, a]) => a !== "honest").map(([id]) => id);
  return [...new Set([...Object.keys(lost), ...attackers])]
    .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
    .map((client) => ({
      client,
      actual: actual.get(client) ?? null,
      lost: lost[client] ?? null,
    }));
}

/** What a round's trace shows, in one sentence. */
export function tapeSentence(round: AttackRound): string {
  const at = round.round_id;
  if (round.clients.length === 0) return `${at}: no verdicts`;
  if (round.score_key === null) return `${at}: Stage 1 did not run`;
  if (round.threshold === null)
    return `${at}: ${formatCount(round.clients.length)} clients, only measured: the policy sets no threshold`;
  const threshold = scoreThreshold(round);
  if (threshold === null)
    return `${at}: ${formatCount(flaggedIn(round).length)} of ${formatCount(round.clients.length)} clients flagged; the threshold is on the whole round`;
  const scored = round.clients.filter((c) => c.score !== null);
  const above = scored.filter((c) => (c.score ?? 0) > threshold).length;
  return `${at}: ${formatCount(above)} of ${formatCount(scored.length)} scored clients above the threshold ${formatScore(threshold)}`;
}

const ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"];

/** "In the attack's first round", from the rounds between the first attack and its detection. */
export function detectionWords(rounds: number | null): string | null {
  if (rounds === null) return null;
  const word = ORDINALS[rounds - 1];
  return word === undefined
    ? `In round ${formatCount(rounds)} of the attack`
    : `In the attack's ${word} round`;
}
