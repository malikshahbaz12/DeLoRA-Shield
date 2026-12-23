/** The firewall's stages as people read them; the engine writes "stage0", "stage1", "stage2". */
import type { ClientRow } from "../api/client";

type Stage = ClientRow["stage"];

export const STAGES: Record<Stage, { name: string; full: string }> = {
  stage0: { name: "Stage 0", full: "Stage 0 (validation)" },
  stage1: { name: "Stage 1", full: "Stage 1 (spectral)" },
  stage2: { name: "Stage 2", full: "Stage 2 (temporal)" },
};

export function decidedBy(stage: Stage): string {
  return `Decided by ${STAGES[stage].full}`;
}
