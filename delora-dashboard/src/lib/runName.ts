/**
 * What a run is, in words. The runs folder names a run by its settings
 * (e2_detection / backdoor-r0.4-a0.5-s0); the console says "Backdoor, 40% attackers, α 0.5, seed 0"
 * under the experiment's name. Only the name is read, so nothing here is more than it says; a part
 * that is not known here stays as it is written.
 */
import type { Schemas } from "../api/client";
import { attackLabel, isMethod, methodLabel } from "./attackNames";
import { formatShare } from "./format";

/** What is needed of a run summary. */
export type NamedRun = Pick<Schemas["ExperimentSummary"], "experiment" | "variant" | "lab"> &
  Partial<Pick<Schemas["ExperimentSummary"], "lab_mode">>;

export interface RunName {
  /** The experiment the run belongs to. */
  group: string;
  /** False when `group` is a phrase of the console rather than a folder name. */
  folder: boolean;
  /** The attack, the way of merging, the session or the live run. Empty when nothing says it. */
  what: string;
  /** True when `what` is an attack: the attackers' share can then stand beside it. */
  attack: boolean;
  /** The share of attackers among the clients. */
  attackers: number | null;
  clients: number | null;
  alpha: number | null;
  seed: number | null;
  /** Parts of the name that are not known here. */
  rest: string[];
}

export const STUDIO_GROUP = "Studio sessions";
export const LIVE_GROUP = "Live runs";
export const QUICK_RUN_GROUP = "Quick runs";
/** Generated updates that show the way to a slash (`delora-bridge rehearse`). */
const REHEARSAL = "rehearsal-";

const NUMBER = String.raw`(\d+(?:\.\d+)?)`;
const SETTING = {
  attackers: new RegExp(`^r${NUMBER}$`),
  clients: /^n(\d+)$/,
  alpha: new RegExp(`^a${NUMBER}$`),
  seed: /^s(\d+)$/,
} as const;
/** A training run keeps its rounds directly in its folder: p2_07_v3_fw_r0.2-s14. */
const TRAINING_RUN = new RegExp(`^(.+?)(?:_r${NUMBER})?-s(\\d+)$`);

/** `given`: the name of the session or the live run behind it (app/useRunNames.ts). */
export function runName(e: NamedRun, given?: string): RunName {
  const name: RunName = {
    group: e.experiment,
    folder: true,
    what: "",
    attack: false,
    attackers: null,
    clients: null,
    alpha: null,
    seed: null,
    rest: [],
  };
  if (e.variant === null) {
    const m = TRAINING_RUN.exec(e.experiment);
    if (m === null) return name;
    return {
      ...name,
      group: m[1] ?? e.experiment,
      attackers: m[2] === undefined ? null : Number(m[2]),
      seed: Number(m[3]),
    };
  }
  // By the folder: `lab` is not known before the first round has a manifest.
  if (e.experiment === "studio" || e.experiment === "live") {
    const [group, word] =
      e.experiment === "live" ? [LIVE_GROUP, "Live run"] : [STUDIO_GROUP, "Session"];
    return { ...name, group, folder: false, what: given ?? `${word} ${e.variant.slice(0, 8)}` };
  }
  if (e.lab || e.experiment === "lab") {
    const seed = /-s(\d+)$/.exec(e.variant)?.[1];
    return {
      ...name,
      group: QUICK_RUN_GROUP,
      folder: false,
      what: e.variant.startsWith(REHEARSAL) ? "Chain rehearsal" : "Quick run",
      seed: seed === undefined ? null : Number(seed),
    };
  }
  e.variant.split("-").forEach((part, i) => {
    for (const [key, pattern] of Object.entries(SETTING) as [keyof typeof SETTING, RegExp][]) {
      const value = pattern.exec(part)?.[1];
      if (value !== undefined) {
        name[key] = Number(value);
        return;
      }
    }
    if (i > 0) name.rest.push(part);
    else if (isMethod(part)) name.what = methodLabel(part);
    else {
      name.what = attackLabel(part);
      name.attack = true;
    }
  });
  return name;
}

/**
 * "Backdoor, 40% attackers, α 0.5, seed 0", or short, where room is scarce: "Backdoor 40%, α 0.5,
 * seed 0". Empty when the name holds no settings.
 */
export function runText(n: RunName, { short = false }: { short?: boolean } = {}): string {
  const share = n.attackers === null ? "" : formatShare(n.attackers);
  const text = n.what === "" ? [] : [n.what];
  if (n.attack && n.what === attackLabel("none")) {
    // Nobody attacked: "0% attackers" would say it twice.
  } else if (short && n.attack && share !== "") text.push(`${text.pop() ?? ""} ${share}`);
  else if (share !== "") text.push(n.attackers === 0 ? "no attackers" : `${share} attackers`);
  if (n.clients !== null) text.push(`${String(n.clients)} clients`);
  text.push(...n.rest);
  if (n.alpha !== null) text.push(`α ${String(n.alpha)}`);
  if (n.seed !== null) text.push(`seed ${String(n.seed)}`);
  return text.join(", ");
}
