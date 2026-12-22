/** Features that do not exist yet, and the milestone that delivers them (proposal WBS). */
export type Milestone = "M5" | "M6" | "M7";

export const MILESTONES = {
  commit: { milestone: "M5", label: "Commit phase on chain" },
  reveal: { milestone: "M5", label: "Reveal phase on chain" },
  settle: { milestone: "M5", label: "Settlement and slashing" },
  contracts: { milestone: "M5", label: "Staking, commit-reveal and slashing contracts" },
  bridge: { milestone: "M6", label: "Engine-to-chain bridge" },
} as const satisfies Record<string, { milestone: Milestone; label: string }>;

export type Feature = keyof typeof MILESTONES;

/** "Arrives in M5" style text for a feature that is not built yet. */
export function arrivesIn(feature: Feature): string {
  return `Arrives in ${MILESTONES[feature].milestone}`;
}
