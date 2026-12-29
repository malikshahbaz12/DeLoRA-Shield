/**
 * Finding a run among hundreds by typing what it is: "backdoor 40 seed 3", "e2 0.4 s0", the name of
 * a Studio session or a live run, the model, a day (2026-12-17) or a piece of the id. Every word has
 * to be found; a whole word counts more than a beginning, and the run's name more than its id, day
 * or mode.
 */
import type { Schemas } from "../api/client";
import { formatShare } from "./format";
import { runName, runText, type RunName } from "./runName";

type Run = Schemas["ExperimentSummary"];

export interface RunRow {
  run: Run;
  name: RunName;
  /** runText(name) */
  text: string;
  /** Lower-case words of the name and settings. */
  words: readonly string[];
  /** Lower-case words of the id, the day and the mode. */
  extra: readonly string[];
}

export interface RunGroup {
  group: string;
  folder: boolean;
  rows: RunRow[];
}

const split = (s: string) => s.toLowerCase().split(/[\s,]+/);
const pieces = (s: string) => split(s).flatMap((w) => [w, ...w.split(/[-_]+/)]);

function rowOf(run: Run, names: ReadonlyMap<string, string>): RunRow {
  const name = runName(run, names.get(run.id));
  const text = runText(name);
  const settings = [
    ...(name.attackers === null
      ? []
      : [`r${String(name.attackers)}`, formatShare(name.attackers).slice(0, -1)]),
    ...(name.alpha === null ? [] : [`a${String(name.alpha)}`]),
    ...(name.seed === null ? [] : [`s${String(name.seed)}`]),
    ...(name.clients === null ? [] : [`n${String(name.clients)}`]),
  ];
  const known = (w: string) => w !== "";
  return {
    run,
    name,
    text,
    words: [...pieces(name.group), ...pieces(text), ...settings].filter(known),
    extra: [
      run.id.toLowerCase(),
      ...pieces(run.variant ?? ""),
      run.lab_mode ?? "",
      ...(run.model != null ? pieces(run.model) : []),
      ...(run.source === "imported" ? ["imported", "replay"] : []),
      (run.last_run_utc ?? "").slice(0, 10),
    ].filter(known),
  };
}

const newest = (rows: readonly RunRow[]) =>
  rows.reduce((t, r) => ((r.run.last_run_utc ?? "") > t ? (r.run.last_run_utc ?? "") : t), "");

const byTime = (a: RunRow, b: RunRow) =>
  (b.run.last_run_utc ?? "").localeCompare(a.run.last_run_utc ?? "") ||
  a.run.id.localeCompare(b.run.id);

const bySettings = (a: RunRow, b: RunRow) =>
  a.name.what.localeCompare(b.name.what) ||
  (a.name.attackers ?? 0) - (b.name.attackers ?? 0) ||
  (a.name.clients ?? 0) - (b.name.clients ?? 0) ||
  (a.name.alpha ?? 0) - (b.name.alpha ?? 0) ||
  (a.name.seed ?? 0) - (b.name.seed ?? 0) ||
  a.run.id.localeCompare(b.run.id);

/** Rows of one experiment stand together, in the order in which they are given. */
export function groupRuns(rows: readonly RunRow[]): RunGroup[] {
  const groups = new Map<string, RunGroup>();
  for (const r of rows) {
    const { group, folder } = r.name;
    const at = groups.get(group);
    if (at === undefined) groups.set(group, { group, folder, rows: [r] });
    else at.rows.push(r);
  }
  return [...groups.values()];
}

/**
 * Every run, the experiment with the newest run first. Sweeps are ordered by their settings;
 * sessions, live runs and quick runs, which have none, by their time. `names`: those that people
 * gave, by the id of the run.
 */
export function runRows(items: readonly Run[], names: ReadonlyMap<string, string>): RunRow[] {
  return groupRuns(items.map((e) => rowOf(e, names)))
    .sort((a, b) => newest(b.rows).localeCompare(newest(a.rows)) || a.group.localeCompare(b.group))
    .flatMap((g) => g.rows.sort(g.folder ? bySettings : byTime));
}

/** The words to look for. "seed 3" and "alpha 0.5" are one word each, so 3 is not taken for a day. */
function wanted(query: string): string[] {
  return split(
    query
      .toLowerCase()
      .replaceAll("α", "alpha")
      .replaceAll(/\bseed\s*=?\s*(\d+)/g, " s$1 ")
      .replaceAll(/\balpha\s*=?\s*(\d+(?:\.\d+)?)/g, " a$1 "),
  ).filter((w) => w !== "");
}

/** 3 for the word itself, 2 for its beginning, 1 for a part of it, 0 for nothing. */
function closeness(word: string, words: readonly string[]): number {
  let best = 0;
  for (const w of words) {
    if (w === word) return 3;
    if (w.startsWith(word)) best = 2;
    else if (best === 0 && word.length > 1 && w.includes(word)) best = 1;
  }
  return best;
}

/** The runs that hold every word of the query, best first; all of them for an empty query. */
export function findRuns(rows: readonly RunRow[], query: string): RunRow[] {
  const words = wanted(query);
  if (words.length === 0) return [...rows];
  return rows
    .flatMap((row) => {
      let score = 0;
      for (const w of words) {
        const s = Math.max(2 * closeness(w, row.words), closeness(w, row.extra));
        if (s === 0) return [];
        score += s;
      }
      return [{ row, score }];
    })
    .sort((a, b) => b.score - a.score)
    .map((r) => r.row);
}
