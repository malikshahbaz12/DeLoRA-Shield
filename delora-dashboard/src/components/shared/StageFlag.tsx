/**
 * StageFlag: whether a firewall stage flagged a client. States: on, off, not-run (the stage is
 * built but did not run for this record, e.g. a policy without Stage 2), or not-available (the
 * stage is not built yet; shows the milestone label instead of a value).
 *
 *   <StageFlag label="Spectral" state={c.spectral_flag ? "on" : "off"} />
 *   <StageFlag label="Sepolia" state="not-available" milestone="M6" />
 *
 * SpectralFlag is Stage 1's flag of one client: a rejected update, or any update of a round too
 * small for Stage 1, was never judged by it, and that is not the same as clear.
 *
 * StageCapabilityFlag reads the stage's availability and milestone from GET /api/v1/capabilities
 * (I-27) instead of hardcoding them:
 *
 *   <StageCapabilityFlag stage="stage2" label="Temporal" flagged={c.temporal_flag} />
 *
 * `compact` is for tables whose header already names the stages (StageFlagHeader): only the lamp is
 * drawn, in a slot of fixed width; its name and state stay in the title and for screen readers.
 */
import { Circle, CircleDot, CircleDashed } from "lucide-react";

import { useStageCapability, type StageId } from "../../api/queries";
import { cn } from "../../lib/cn";

export type StageFlagState = "on" | "off" | "not-run" | "not-available";

/** The header over two compact flags. */
export function StageFlagHeader() {
  return (
    <span className="inline-flex">
      <span className="sr-only">Flags: </span>
      <span className="w-14">Spectral</span>
      <span className="w-14">Temporal</span>
    </span>
  );
}

export function StageFlag({
  label,
  state,
  milestone,
  notRun = "not run by this record's policy",
  compact = false,
}: {
  label: string;
  state: StageFlagState;
  milestone?: string | undefined;
  /** Why the stage did not run, for the state "not-run". */
  notRun?: string;
  compact?: boolean;
}) {
  const text =
    state === "on"
      ? "flagged"
      : state === "off"
        ? "clear"
        : state === "not-run"
          ? notRun
          : `Arrives in ${milestone ?? "a later milestone"}`;
  const Icon = state === "on" ? CircleDot : state === "off" ? Circle : CircleDashed;
  if (compact) {
    return (
      <span className="inline-flex w-14 items-center" title={`${label}: ${text}`}>
        <Icon
          aria-hidden
          className={cn("size-4", state === "on" ? "text-quarantine" : "text-ink-subtle")}
        />
        <span className="sr-only">
          {label}: {text}
        </span>
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-sm whitespace-nowrap",
        state === "on" ? "font-medium text-quarantine" : "text-ink-muted",
      )}
      title={`${label}: ${text}`}
    >
      <Icon aria-hidden className="size-4" />
      <span>
        {label}
        <span className="sr-only">: {text}</span>
        {state === "not-available" && milestone !== undefined && (
          <span aria-hidden> ({milestone})</span>
        )}
      </span>
    </span>
  );
}

export function SpectralFlag({
  flagged,
  compact = false,
}: {
  flagged: boolean | null | undefined;
  compact?: boolean;
}) {
  return (
    <StageFlag
      label="Spectral"
      state={flagged == null ? "not-run" : flagged ? "on" : "off"}
      notRun="Stage 1 did not judge this update"
      compact={compact}
    />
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
  compact = false,
}: {
  stage: StageId;
  label: string;
  flagged: boolean | null | undefined;
  compact?: boolean;
}) {
  const cap = useStageCapability(stage);
  if (cap === undefined) {
    // Capabilities still loading (or unreachable): name the stage, claim nothing about it.
    return (
      <span className={compact ? "inline-block w-14" : "text-sm whitespace-nowrap text-ink-muted"}>
        <span className={compact ? "sr-only" : undefined}>{label}</span>
      </span>
    );
  }
  if (!cap.available) {
    return (
      <StageFlag
        label={label}
        state="not-available"
        milestone={cap.milestone ?? undefined}
        compact={compact}
      />
    );
  }
  if (flagged === null || flagged === undefined) {
    return <StageFlag label={label} state="not-run" compact={compact} />;
  }
  return <StageFlag label={label} state={flagged ? "on" : "off"} compact={compact} />;
}
