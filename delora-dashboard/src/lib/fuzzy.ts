/**
 * Fuzzy matching for the command palette (I-26): the query's characters must appear in order in
 * the text (case-insensitive). Consecutive matches, matches at word starts and an early first
 * match score higher. Returns null when the query does not match.
 */
export interface FuzzyMatch {
  score: number;
  /** Indices of the matched characters in the text, for highlighting. */
  indices: number[];
}

const WORD_BREAK = /[\s\-_/.:·]/;

export function fuzzyMatch(query: string, text: string): FuzzyMatch | null {
  const q = query.trim().toLowerCase();
  if (q === "") return { score: 0, indices: [] };
  const t = text.toLowerCase();
  const indices: number[] = [];
  let score = 0;
  let from = 0;
  let previous = -2;
  for (const ch of q) {
    if (ch === " ") continue;
    const at = t.indexOf(ch, from);
    if (at < 0) return null;
    let points = 1;
    if (at === previous + 1) points += 4;
    if (at === 0 || WORD_BREAK.test(t.charAt(at - 1))) points += 3;
    score += points;
    indices.push(at);
    previous = at;
    from = at + 1;
  }
  // Prefer matches that start early and texts that are short.
  score -= (indices[0] ?? 0) * 0.1 + t.length * 0.01;
  return { score, indices };
}

/** A match on the primary text (e.g. a label) always outranks one found only in the extra text. */
export const PRIMARY_BONUS = 1000;

/**
 * Items that match, best first; ties keep their original order. `primary` is what the user
 * reads (a label); `extra` adds words that also match (group, keywords) but rank lower.
 */
export function fuzzyFilter<T>(
  query: string,
  items: readonly T[],
  primary: (item: T) => string,
  extra?: (item: T) => string,
): T[] {
  if (query.trim() === "") return [...items];
  const score = (item: T): number | null => {
    const main = fuzzyMatch(query, primary(item));
    if (main !== null) return main.score + PRIMARY_BONUS;
    if (!extra) return null;
    return fuzzyMatch(query, `${primary(item)} ${extra(item)}`)?.score ?? null;
  };
  return items
    .map((item, order) => ({ item, order, score: score(item) }))
    .filter((x): x is { item: T; order: number; score: number } => x.score !== null)
    .sort((a, b) => b.score - a.score || a.order - b.order)
    .map((x) => x.item);
}
