/**
 * StageFlag: whether a firewall stage flagged a client. States: on, off, not-run (the stage is
 * built but did not run for this record, e.g. a policy without Stage 2), or not-available (the
 * stage is not built yet; shows the milestone label instead of a value).
 *
 *   <StageFlag label="Spectral" state={c.spectral_flag ? "on" : "off"} />
 *   <StageFlag label="Temporal" state="not-available" milestone="M4" />
 *
 * StageCapabilityFlag reads the stage's availability and milestone from GET /api/v1/capabilities
 * (I-27) instead of hardcoding them:
 *
 *   <StageCapabilityFlag stage="stage2" label="Temporal" flagged={c.temporal_flag} />
 */
import { Circle, CircleDot, CircleDashed } from "lucide-react";

import { useStageCapability, type StageId } from "../../api/queries";
import { cn } from "../../lib/cn";

export type StageFlagState = "on" | "off" | "not-run" | "not-available";

export function StageFlag({
  label,
  state,
  milestone,
}: {
  label: string;
  state: StageFlagState;
  milestone?: string | undefined;
}) {
  const text =
    state === "on"
      ? "flagged"
      : state === "off"
        ? "clear"
        : state === "not-run"
          ? "not run by this record's policy"
          : `Arrives in ${milestone ?? "a later milestone"}`;
  const Icon = state === "on" ? CircleDot : state === "off" ? Circle : CircleDashed;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-sm whitespace-nowrap",
        state === "on" ? "text-quarantine" : "text-ink-muted",
      )}
      title={`${label}: ${text}`}
    >
      <Icon aria-hidden className="size-3.5" />
      <span>
        {label}
        <span className="sr-only">: {text}</span>
        {state === "not-available" && milestone !== undefined && (
          <span aria-hidden> · {milestone}</span>
        )}
      </span>
    </span>
  );
}

/**
 * A stage's flag; "not-available" with the engine's milestone until the engine reports it built,
 * then "not-run" for a null flag (the record's policy did not run the stage).
 */
export function StageCapabilityFlag({
  stage,
  label,
  flagged,
}: {
  stage: StageId;
  label: string;
  flagged: boolean | null | undefined;
}) {
  const cap = useStageCapability(stage);
  if (cap === undefined) {
    // Capabilities still loading (or unreachable): name the stage, claim nothing about it.
    return <span className="text-sm whitespace-nowrap text-ink-muted">{label}</span>;
  }
  if (!cap.available) {
    return <StageFlag label={label} state="not-available" milestone={cap.milestone ?? undefined} />;
  }
  if (flagged === null || flagged === undefined) {
    return <StageFlag label={label} state="not-run" />;
  }
  return <StageFlag label={label} state={flagged ? "on" : "off"} />;
}
