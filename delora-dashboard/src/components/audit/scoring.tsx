/**
 * Which scoring of a round a record belongs to (N-4). A round can be scored more than once, with
 * another policy or the same one, and the log keeps them all. The round's result, and with it every
 * other page, shows the last one: "Current". The API says which it is; nothing is compared here.
 */
import type { Schemas } from "../../api/client";

export type AuditRecord = Schemas["AuditRecord"];

export const scoringWord = (current: boolean | null): string =>
  current === null ? "—" : current ? "Current" : "Earlier";

export const scoringHelp = (current: boolean | null): string =>
  current === null
    ? "This round has no result."
    : current
      ? "The round's result counts this record; the other pages show it."
      : "The round was scored again later; the other pages show the newer scoring.";

export function Scoring({ current }: { current: boolean | null }) {
  return <span title={scoringHelp(current)}>{scoringWord(current)}</span>;
}

/** The score the verdict rests on: the projected peer score, or the combined score before it. */
export function keyScore(record: AuditRecord): { key: string; value: number } | null {
  const scores = record.scores as Record<string, number | undefined>;
  for (const key of ["projected_peer", "combined"]) {
    const value = scores[key];
    if (value !== undefined) return { key, value };
  }
  return null;
}

/**
 * What tells scorings of one run apart: the run tag without the name of the run on screen. The id of
 * the run holds that name after `--`, with `_` for whatever a link cannot carry, and is known before
 * the list of runs is: a tag that became shorter later would move the columns.
 */
export function shortTag(tag: string | null, run: string | null): string {
  if (tag === null) return "—";
  const at = tag.indexOf("|");
  const own = run?.split("--").slice(1).join("--") ?? "";
  const named = tag.slice(0, Math.max(at, 0)).replace(/[^A-Za-z0-9_-]/g, "_");
  return named !== "" && named === own ? tag.slice(at + 1) : tag;
}
