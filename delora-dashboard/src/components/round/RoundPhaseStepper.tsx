/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- the tooltip trigger must be reachable and open from the keyboard */
/**
 * Round phases: Commit · Reveal · Validate · Spectral · Temporal · Aggregate · Settle.
 * Validate, Spectral and Aggregate are derived from round data (round_result.json and the
 * aggregate evidence in the round folder). Commit, Reveal and Settle arrive in M5: they are greyed
 * with that tooltip. Temporal (Stage 2) follows GET /api/v1/capabilities (I-27): greyed with the
 * engine's milestone until the engine reports the stage built.
 */
import { Check, Circle, CircleDashed, Minus } from "lucide-react";

import type { Schemas } from "../../api/client";
import { useStageCapability } from "../../api/queries";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { arrivesIn, type Feature } from "../../lib/milestones";

type RoundDetail = Schemas["RoundDetail"];
type StageCapability = Schemas["StageCapability"];
export type PhaseState = "done" | "active" | "pending" | "skipped" | "not-available";

export interface Phase {
  key: string;
  label: string;
  state: PhaseState;
  note: string;
}

const LATER: Record<string, Feature> = {
  commit: "commit",
  reveal: "reveal",
  settle: "settle",
};

/**
 * Exported for tests. `round` undefined means the round is still loading or has no result.
 * `stage2` is the Temporal stage's capability; undefined while capabilities load.
 */
export function phasesFor(round: RoundDetail | undefined, stage2?: StageCapability): Phase[] {
  const r = round?.result;
  const counts = r?.verdict_counts ?? {};
  const validated = Object.values(counts).reduce((a, b) => a + b, 0);
  const stage1Ran = r !== undefined && r.stage1_ms !== null && (r.eigenvalues ?? []).length > 0;
  const agg = round?.aggregate ?? null;
  const later = (key: string, label: string): Phase => {
    const feature = LATER[key];
    return { key, label, state: "not-available", note: feature ? arrivesIn(feature) : "" };
  };
  return [
    later("commit", "Commit"),
    later("reveal", "Reveal"),
    {
      key: "validate",
      label: "Validate",
      state: r === undefined ? "pending" : validated > 0 ? "done" : "pending",
      note:
        r === undefined
          ? "No round result yet"
          : `Stage 0 checked every update (${String(validated)} verdicts)`,
    },
    {
      key: "spectral",
      label: "Spectral",
      state: r === undefined ? "pending" : stage1Ran ? "done" : "skipped",
      note:
        r === undefined
          ? "No round result yet"
          : stage1Ran
            ? `Stage 1 ran (rule ${r.decision_rule})`
            : "Stage 1 did not run (too few valid updates)",
    },
    stage2?.available === true
      ? {
          key: "temporal",
          label: "Temporal",
          state: "pending",
          note: "Stage 2 is available; this round's result carries no temporal evidence",
        }
      : {
          key: "temporal",
          label: "Temporal",
          state: "not-available",
          note:
            stage2?.milestone != null
              ? `Arrives in ${stage2.milestone}`
              : stage2 === undefined
                ? "Checking availability"
                : "Not available in this deployment",
        },
    {
      key: "aggregate",
      label: "Aggregate",
      state: agg !== null ? "done" : r !== undefined ? "pending" : "pending",
      note:
        agg !== null
          ? `Merged: ${agg.artifact}${agg.method !== null ? ` (${agg.method})` : ""}`
          : "No aggregate artifact for this round; the firewall-in-the-loop merge arrives in M4",
    },
    later("settle", "Settle"),
  ];
}

const ICON = {
  done: Check,
  active: Circle,
  pending: Circle,
  skipped: Minus,
  "not-available": CircleDashed,
} as const;

export function RoundPhaseStepper({ round }: { round: RoundDetail | undefined }) {
  const phases = phasesFor(round, useStageCapability("stage2"));
  return (
    <ol
      aria-label="Round phases"
      className="flex flex-wrap items-center gap-1 rounded-md border border-border bg-surface px-3 py-2"
    >
      {phases.map((p, i) => {
        const Icon = ICON[p.state];
        const stateText = p.state === "not-available" ? p.note : p.state;
        return (
          <li key={p.key} className="flex items-center gap-1">
            <Tooltip content={p.note}>
              <span
                tabIndex={0}
                aria-label={`${p.label}: ${stateText}`}
                data-state={p.state}
                className={cn(
                  "inline-flex h-7 items-center gap-1.5 rounded-sm px-2 text-sm",
                  p.state === "done" && "font-medium text-ink",
                  p.state === "pending" && "text-ink-muted",
                  p.state === "skipped" && "text-ink-muted",
                  p.state === "not-available" && "text-ink-muted",
                )}
              >
                <Icon aria-hidden className={cn("size-3.5", p.state === "done" && "text-allow")} />
                {p.label}
              </span>
            </Tooltip>
            {i < phases.length - 1 && <span aria-hidden className="h-px w-3 bg-border" />}
          </li>
        );
      })}
    </ol>
  );
}
