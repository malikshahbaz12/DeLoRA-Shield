/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- the tooltip trigger must be reachable and open from the keyboard */
/**
 * Round phases on one line: Commit · Reveal · Validate · Spectral · Temporal · Aggregate · Settle,
 * each with the one fact the round recorded about it ("20 checked", "in 207 ms", "did not run"). A
 * solid mark ran, a crossed ring was skipped, a dashed ring is not built yet.
 * Validate, Spectral and Aggregate are derived from round data (round_result.json and the
 * aggregate evidence in the round folder). Commit, Reveal and Settle belong to the contracts: they
 * say what the bridge has settled there (GET /chain/rounds), and are dashed when nothing is
 * deployed or when this round is not on the chain. Temporal (Stage 2) is done when the round's
 * clients carry its evidence; otherwise GET /api/v1/capabilities (I-27) says whether the engine has
 * the stage at all.
 */
import type { ClientRow, Schemas } from "../../api/client";
import { useStageCapability } from "../../api/queries";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { formatCount, formatDurationMs } from "../../lib/format";
import { arrivesIn, MILESTONES, type Feature } from "../../lib/milestones";
import { standing, type LedgerRound } from "../chain/ledger";
import { useRoundOnChain, type RoundOnChain } from "../chain/useRoundOnChain";
import { becauseOf } from "../model/lineageText";
import { Station, type PhaseState } from "../shared/Station";
import { ranStage1 } from "./RoundNotice";

export type { PhaseState };

type RoundDetail = Schemas["RoundDetail"];
type StageCapability = Schemas["StageCapability"];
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

type ChainPhase = "commit" | "reveal" | "settle";

/** What the contracts say about one of their three phases. */
function onContracts(key: ChainPhase, r: LedgerRound): Pick<Phase, "state" | "fact" | "note"> {
  const closed = r.phase === "finalized";
  const judged = closed || r.phase === "verifying";
  const of = (n: number, all: number) => `${formatCount(n)} of ${formatCount(all)}`;
  switch (key) {
    case "commit":
      return {
        state: r.phase === null ? "pending" : r.phase === "commit" ? "active" : "done",
        fact: r.phase === null ? "—" : of(r.committed, r.clients),
        note: `${of(r.committed, r.clients)} clients sent the hash of their update to the chain`,
      };
    case "reveal":
      return {
        state: judged ? "done" : r.phase === "reveal" ? "active" : "pending",
        fact: judged || r.phase === "reveal" ? of(r.revealed, r.committed) : "—",
        note: `${of(r.revealed, r.committed)} clients showed the update behind their hash`,
      };
    case "settle":
      return {
        state: closed ? "done" : r.phase === "verifying" ? "active" : "pending",
        // "Commits" is where the round stands, and says nothing of this phase
        fact: r.status === "open" && !judged ? "—" : standing(r).word,
        note: `Round ${String(r.number ?? "")} on the chain: ${standing(r).word}`,
      };
  }
}

/**
 * Exported for tests. `round` undefined means the round is still loading or has no result.
 * `stage2` is the Temporal stage's capability; undefined while capabilities load.
 * `temporalRan` is ranStage2 of the round's clients; undefined while they load.
 * `onChain` is what the contracts have of the round (useRoundOnChain).
 */
export function phasesFor(
  round: RoundDetail | undefined,
  stage2?: StageCapability,
  temporalRan?: boolean,
  onChain?: RoundOnChain,
): Phase[] {
  const r = round?.result;
  const counts = r?.verdict_counts ?? {};
  const validated = Object.values(counts).reduce((a, b) => a + b, 0);
  const stage1Ran = r !== undefined && ranStage1(r);
  const agg = round?.aggregate ?? null;
  /** The round was to be merged, and no update was let in. */
  const none = agg?.included === 0;
  const chained = (key: ChainPhase & Feature, label: string): Phase => {
    if (onChain === "loading")
      return {
        key,
        label,
        state: "pending",
        fact: "—",
        note: "No answer from the bridge's record yet",
      };
    if (onChain === null)
      return {
        key,
        label,
        state: "not-available",
        fact: "not on the chain",
        note: "This run is not attached to the bridge, so its rounds are not settled",
      };
    if (onChain !== undefined && "waits" in onChain)
      return onChain.from === null
        ? {
            key,
            label,
            state: "pending",
            fact: "waits",
            note: "This round waits for the bridge, which settles the oldest rounds first",
          }
        : {
            key,
            label,
            state: "not-available",
            fact: "not on the chain",
            note: `The bridge settles this run from ${onChain.from} on, so this round is left out`,
          };
    if (onChain !== undefined) return { key, label, ...onContracts(key, onChain) };
    const { label: name, today } = MILESTONES[key];
    const note = arrivesIn(key);
    const help = `${name}: ${today.text}. ${note}.`;
    return { key, label, state: "not-available", fact: today.word, note, help };
  };
  return [
    chained("commit", "Commit"),
    chained("reveal", "Reveal"),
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
      state: agg === null ? "pending" : none ? "skipped" : "done",
      // "trimmed_mean (engine aggregator)": the note below the pointer keeps the whole text
      fact:
        agg === null
          ? r
            ? "not merged"
            : "—"
          : none
            ? "nothing merged"
            : (agg.method ?? "merged").replace(/ \(.*\)$/, "").replaceAll("_", " "),
      note:
        agg === null
          ? "No aggregate artifact for this round"
          : none
            ? `Nothing was merged${becauseOf(agg.method)} (${agg.artifact})`
            : `Merged: ${agg.artifact}${agg.method !== null ? ` (${agg.method})` : ""}`,
    },
    chained("settle", "Settle"),
  ];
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
  const onChain = useRoundOnChain(round?.experiment_id, round?.round_id);
  const phases = phasesFor(round, useStageCapability("stage2"), ran, onChain);
  return (
    <ol
      aria-label="Round phases"
      className={cn(
        "flex flex-wrap items-center gap-x-0.5 gap-y-2 px-5 py-3",
        framed && "rounded-lg border border-border bg-surface",
      )}
    >
      {phases.map((p, i) => {
        const next = phases[i + 1];
        const built = p.state !== "not-available";
        const stateText = built ? p.state : (p.help ?? p.note);
        return (
          <li
            key={p.key}
            className={cn(
              "flex min-w-0 items-center gap-2 text-sm whitespace-nowrap",
              next === undefined ? "flex-none" : built ? "flex-[1_1_auto]" : "flex-[0.4_1_auto]",
            )}
          >
            {next !== undefined && (
              <span
                aria-hidden
                className={cn(
                  "order-last mr-1.5 min-w-3 flex-1 border-t",
                  p.state === "done" && next.state === "done"
                    ? "border-ink"
                    : next.state === "not-available" || !built
                      ? "border-dashed border-border-strong"
                      : "border-border-strong",
                )}
              />
            )}
            <Tooltip content={p.help ?? p.note}>
              <span
                tabIndex={0}
                aria-label={`${p.label}: ${stateText}${p.state === "done" || p.state === "active" ? `, ${p.fact}` : ""}`}
                data-state={p.state}
                className="flex items-center gap-2 rounded-sm"
              >
                <Station state={p.state} />
                <span className={p.state === "done" ? "font-medium text-ink" : "text-ink-muted"}>
                  {p.label}
                </span>
                {built && <span className="text-ink-muted tabular">{p.fact}</span>}
              </span>
            </Tooltip>
          </li>
        );
      })}
    </ol>
  );
}
