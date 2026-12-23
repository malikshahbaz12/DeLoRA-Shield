/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- the tooltip trigger must be reachable and open from the keyboard */
/**
 * Round phases on one line: Commit · Reveal · Validate · Spectral · Temporal · Aggregate · Settle,
 * each with the one fact the round recorded about it ("20 checked", "in 207 ms", "did not run"). A
 * solid mark ran, a crossed ring was skipped, a dashed ring is not built yet.
 * Validate, Spectral and Aggregate are derived from round data (round_result.json and the
 * aggregate evidence in the round folder). Commit, Reveal and Settle belong to the contracts (M5),
 * which are not deployed: they are greyed and say so. Temporal (Stage 2) is done when the round's clients carry its evidence;
 * otherwise GET /api/v1/capabilities (I-27) says whether the engine has the stage at all.
 */
import type { ClientRow, Schemas } from "../../api/client";
import { useStageCapability } from "../../api/queries";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { formatCount, formatDurationMs } from "../../lib/format";
import { arrivesIn, MILESTONES, type Feature } from "../../lib/milestones";
import { ranStage1 } from "./FormatCheckNotice";

type RoundDetail = Schemas["RoundDetail"];
type StageCapability = Schemas["StageCapability"];
export type PhaseState = "done" | "active" | "pending" | "skipped" | "not-available";

export interface Phase {
  key: string;
  label: string;
  state: PhaseState;
  /** What the round recorded about the phase, in two or three words. */
  fact: string;
  note: string;
  /** What the tooltip says, when that is more than the note. */
  help?: string;
}

const NOT_RUN = "did not run";

/** Whether Stage 2 scored the round: its flag is null when the stage did not run (ADR-019). */
export function ranStage2(clients: readonly ClientRow[]): boolean {
  return clients.some((c) => c.temporal_flag != null);
}

/**
 * Exported for tests. `round` undefined means the round is still loading or has no result.
 * `stage2` is the Temporal stage's capability; undefined while capabilities load.
 * `temporalRan` is ranStage2 of the round's clients; undefined while they load.
 */
export function phasesFor(
  round: RoundDetail | undefined,
  stage2?: StageCapability,
  temporalRan?: boolean,
): Phase[] {
  const r = round?.result;
  const counts = r?.verdict_counts ?? {};
  const validated = Object.values(counts).reduce((a, b) => a + b, 0);
  const stage1Ran = r !== undefined && ranStage1(r);
  const agg = round?.aggregate ?? null;
  const later = (key: Feature, label: string): Phase => {
    const { label: name, today } = MILESTONES[key];
    const note = arrivesIn(key);
    const help = `${name}: ${today.text}. ${note}.`;
    return { key, label, state: "not-available", fact: today.word, note, help };
  };
  return [
    later("commit", "Commit"),
    later("reveal", "Reveal"),
    {
      key: "validate",
      label: "Validate",
      state: r === undefined ? "pending" : validated > 0 ? "done" : "pending",
      fact: r === undefined ? "—" : `${formatCount(validated)} checked`,
      note:
        r === undefined
          ? "No round result yet"
          : `Stage 0 checked every update (${String(validated)} verdicts)`,
    },
    {
      key: "spectral",
      label: "Spectral",
      state: r === undefined ? "pending" : stage1Ran ? "done" : "skipped",
      fact: r === undefined ? "—" : stage1Ran ? `in ${formatDurationMs(r.stage1_ms)}` : NOT_RUN,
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
          state: temporalRan === undefined ? "pending" : temporalRan ? "done" : "skipped",
          fact: temporalRan === undefined ? "—" : temporalRan ? "compared" : NOT_RUN,
          note:
            temporalRan === undefined
              ? "Waiting for the round's clients"
              : temporalRan
                ? "Stage 2 compared each client with its own earlier rounds"
                : "Stage 2 did not run: this round's policy has no Stage 2 settings",
        }
      : {
          key: "temporal",
          label: "Temporal",
          state: "not-available",
          fact: stage2?.milestone != null ? `Arrives in ${stage2.milestone}` : "—",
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
      state: agg !== null ? "done" : "pending",
      // "trimmed_mean (engine aggregator)": the note below the pointer keeps the whole text
      fact:
        agg !== null
          ? (agg.method ?? "merged").replace(/ \(.*\)$/, "").replaceAll("_", " ")
          : r
            ? "not merged"
            : "—",
      note:
        agg !== null
          ? `Merged: ${agg.artifact}${agg.method !== null ? ` (${agg.method})` : ""}`
          : "No aggregate artifact for this round",
    },
    later("settle", "Settle"),
  ];
}

/** The mark on the line: ink only, because a phase is not a verdict. */
function Station({ state }: { state: PhaseState }) {
  const built = state !== "not-available";
  return (
    <svg width="16" height="16" aria-hidden className="relative block bg-surface">
      <circle
        cx={8}
        cy={8}
        r={5}
        strokeWidth={1.5}
        strokeDasharray={built ? undefined : "2.4 2"}
        className={cn(
          state === "done" ? "fill-ink stroke-ink" : "fill-surface",
          state !== "done" && (built ? "stroke-ink-muted" : "stroke-ink-subtle"),
        )}
      />
      {state === "skipped" && (
        <line x1={3} x2={13} y1={13} y2={3} strokeWidth={1.5} className="stroke-ink-muted" />
      )}
      {state === "active" && <circle cx={8} cy={8} r={2} className="fill-ink" />}
    </svg>
  );
}

export function RoundPhaseStepper({
  round,
  clients,
  framed = true,
}: {
  round: RoundDetail | undefined;
  clients: readonly ClientRow[] | undefined;
  /** False when it stands inside another surface, e.g. under the readout strip. */
  framed?: boolean;
}) {
  const ran = clients === undefined ? undefined : ranStage2(clients);
  const phases = phasesFor(round, useStageCapability("stage2"), ran);
  return (
    <ol
      aria-label="Round phases"
      className={cn(
        "grid grid-cols-2 gap-y-3 px-4 py-3 sm:grid-cols-4 lg:grid-cols-7",
        framed && "rounded-md border border-border bg-surface",
      )}
    >
      {phases.map((p, i) => {
        const next = phases[i + 1];
        const stateText = p.state === "not-available" ? (p.help ?? p.note) : p.state;
        return (
          <li key={p.key} className="relative min-w-0">
            {next !== undefined && (
              <span
                aria-hidden
                className={cn(
                  "absolute top-2 right-0 left-4 border-t",
                  p.state === "done" && next.state === "done"
                    ? "border-ink"
                    : next.state === "not-available" || p.state === "not-available"
                      ? "border-dashed border-border-strong"
                      : "border-border-strong",
                )}
              />
            )}
            <Tooltip content={p.help ?? p.note}>
              <span
                tabIndex={0}
                aria-label={`${p.label}: ${stateText}${p.state === "done" ? `, ${p.fact}` : ""}`}
                data-state={p.state}
                className="inline-block max-w-full rounded-sm pr-3"
              >
                <Station state={p.state} />
                <span
                  className={cn(
                    "mt-1.5 block text-sm",
                    p.state === "done" ? "font-medium text-ink" : "text-ink-muted",
                  )}
                >
                  {p.label}
                </span>
                <span className="block truncate text-xs text-ink-muted tabular">{p.fact}</span>
              </span>
            </Tooltip>
          </li>
        );
      })}
    </ol>
  );
}
