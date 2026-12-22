/** What a running lab job is doing, in words. */
import type { Schemas } from "../../api/client";

type LabJob = Schemas["LabJob"];

/** The worker's own names for its steps (delora_api/lab/worker.py), as the reader would say them. */
const STEP_TEXT: Record<string, string> = {
  stage0: "Checking each update (Stage 0)",
  stage1: "Comparing the updates (Stage 1)",
  aggregate: "Merging the allowed updates",
};

export function stepText(job: Pick<LabJob, "step" | "request">): string | null {
  if (job.step === "simulate") {
    return job.request.mode === "real" ? "Training client updates" : "Generating client updates";
  }
  return job.step === null ? null : (STEP_TEXT[job.step] ?? job.step);
}

/**
 * The worker's latest own line ("trained 5/10 client updates", "round-001: Stage 1 ran …"). The
 * log also holds what the training libraries print, which says nothing about progress.
 */
export function latestLine(log: readonly string[]): string | null {
  return log.findLast((line) => /^(trained \d+\/\d+ |round-\d+: |loading )/.test(line)) ?? null;
}
