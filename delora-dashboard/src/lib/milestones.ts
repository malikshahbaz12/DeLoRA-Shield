/** Features that do not run yet: what is true of them today, and their milestone (proposal WBS). */
export type Milestone = "M5" | "M6" | "M7";

/** In a word for a small mark, and as the end of a sentence. */
interface Today {
  word: string;
  text: string;
}
const TESTED: Today = { word: "not deployed", text: "written and tested, not deployed" };
const IDLE: Today = { word: "not running", text: "built, not running here" };

export const MILESTONES = {
  commit: { milestone: "M5", label: "Commit phase on chain", today: TESTED },
  reveal: { milestone: "M5", label: "Reveal phase on chain", today: TESTED },
  settle: { milestone: "M5", label: "Settlement and slashing", today: TESTED },
  contracts: {
    milestone: "M5",
    label: "Staking, commit-reveal and slashing contracts",
    today: TESTED,
  },
  bridge: { milestone: "M6", label: "Engine-to-chain bridge", today: IDLE },
} as const satisfies Record<string, { milestone: Milestone; label: string; today: Today }>;

export type Feature = keyof typeof MILESTONES;

/** "Arrives in M5" style text for a feature that does not run yet. */
export function arrivesIn(feature: Feature): string {
  return `Arrives in ${MILESTONES[feature].milestone}`;
}
