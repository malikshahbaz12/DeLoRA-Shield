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
    ? "This round has no result yet."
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

/** What tells scorings of one run apart: the run tag without the name of the run on screen. */
export function shortTag(tag: string | null, variant: string | null | undefined): string {
  if (tag === null) return "—";
  return variant && tag.startsWith(`${variant}|`) ? tag.slice(variant.length + 1) : tag;
}
