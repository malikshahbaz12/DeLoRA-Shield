/**
 * StageFlag: whether a firewall stage flagged a client. States: on, off, or not-available (the
 * stage is not built yet; shows the milestone label instead of a value).
 *
 *   <StageFlag label="Spectral" state={c.spectral_flag ? "on" : "off"} />
 *   <StageFlag label="Temporal" state="not-available" milestone="M4" />
 */
import { Circle, CircleDot, CircleDashed } from "lucide-react";

import { cn } from "../../lib/cn";

export type StageFlagState = "on" | "off" | "not-available";

export function StageFlag({
  label,
  state,
  milestone,
}: {
  label: string;
  state: StageFlagState;
  milestone?: string;
}) {
  const text =
    state === "on"
      ? "flagged"
      : state === "off"
        ? "clear"
        : `Arrives in ${milestone ?? "a later milestone"}`;
  const Icon = state === "on" ? CircleDot : state === "off" ? Circle : CircleDashed;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-sm whitespace-nowrap",
        state === "on" ? "text-quarantine" : "text-muted",
      )}
      title={`${label}: ${text}`}
    >
      <Icon aria-hidden className="size-3.5" />
      <span>
        {label}
        <span className="sr-only">: {text}</span>
        {state === "not-available" && <span aria-hidden> · {milestone}</span>}
      </span>
    </span>
  );
}
