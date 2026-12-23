/**
 * RoundLife: the life of a round on the chain and of the stake in it, read from top to bottom like
 * a log (docs/architecture/CONTRACTS.md). Beside the text run six clients as an example, one strand
 * each: a bare line is free stake, a line in a sleeve is locked stake. The firewall crosses them
 * between two phases, off the chain; the strand it blocks ends, half burned and half shared out.
 *
 * It explains and does not count. Given a chain (`on`), it also says where the current round
 * stands; that sentence is the only reading in it.
 *
 *   <RoundLife />                              nothing deployed: dashed marks
 *   <RoundLife on={{ round, now }} />
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { formatTime, isoFromSeconds } from "../../lib/format";
import { VERDICTS, type Verdict } from "../../lib/verdicts";
import { Station, type PhaseState } from "../shared/Station";
import { Mark2D } from "../spectral/Shapes2D";
import { CONTRACT_PHASES, type ContractPhase } from "./abi";
import { roundNow } from "./chainRound";
import type { ChainRound } from "./readChain";

const VERDICT_OF: readonly Verdict[] = ["ALLOW", "QUARANTINE", "ALLOW", "BLOCK", "ALLOW", "ALLOW"];
const STRANDS = VERDICT_OF.map((_, i) => i);
const BLOCKED = VERDICT_OF.indexOf("BLOCK");

/** The marks of a row stand level with the name of its phase. */
const LEVEL = 24;
const SHARED = LEVEL + 20;
const BURNED = SHARED + 20;

const across = (i: number) => `${String(((i + 0.5) / STRANDS.length) * 100)}%`;

function Line({
  i,
  from = 0,
  to = "100%",
  width = 1.5,
  className = "stroke-ink-subtle",
}: {
  i: number;
  from?: number;
  to?: number | string;
  width?: number;
  className?: string;
}) {
  return (
    <line
      x1={across(i)}
      x2={across(i)}
      y1={from}
      y2={to}
      strokeWidth={width}
      className={className}
    />
  );
}

/** Locked stake: the same line inside a sleeve. */
function Locked({
  core,
  ...at
}: {
  i: number;
  from?: number;
  to?: number | string;
  core?: string;
}) {
  return (
    <>
      <Line {...at} width={9} className="stroke-border-strong" />
      <Line {...at} width={7} className="stroke-surface" />
      <Line {...at} {...(core === undefined ? {} : { className: core })} />
    </>
  );
}

/** Draws in px around a point of a strand. */
function On({ i, y, children }: { i: number; y: number; children: ReactNode }) {
  return (
    <svg x={across(i)} y={y} width={1} height={1} className="overflow-visible">
      {children}
    </svg>
  );
}

const Sent = () => <circle r={5} strokeWidth={1.5} className="fill-surface stroke-ink" />;
const Shown = () => <circle r={5.5} strokeWidth={1.5} className="fill-ink stroke-surface" />;
const Judged = ({ verdict, hollow = false }: { verdict: Verdict; hollow?: boolean }) => (
  <Mark2D
    verdict={verdict}
    x={0}
    y={0}
    r={5.5}
    fill={hollow ? "var(--ds-surface)" : `var(${VERDICTS[verdict].cssVar})`}
    stroke={hollow ? `var(${VERDICTS[verdict].cssVar})` : "var(--ds-surface)"}
  />
);
const Cross = () => (
  <path d="M-4 -4L4 4M4 -4L-4 4" strokeWidth={1.75} className="fill-none stroke-block" />
);

const PICTURES: Record<"commit" | "reveal" | "firewall" | "verify" | "finish", ReactNode> = {
  commit: STRANDS.map((i) => (
    <g key={i}>
      <Line i={i} to={LEVEL} />
      <Locked i={i} from={LEVEL} />
      <On i={i} y={LEVEL}>
        <Sent />
      </On>
    </g>
  )),
  reveal: STRANDS.map((i) => (
    <g key={i}>
      <Locked i={i} />
      <On i={i} y={LEVEL}>
        <Shown />
      </On>
    </g>
  )),
  firewall: (
    <>
      {STRANDS.map((i) => (
        <g key={i}>
          <Locked i={i} />
          {i === BLOCKED && <Line i={i} from={LEVEL} width={2.5} className="stroke-block" />}
        </g>
      ))}
      <line
        x1={0}
        x2="100%"
        y1={LEVEL}
        y2={LEVEL}
        strokeWidth={1.5}
        strokeDasharray="4 3"
        className="stroke-ink"
      />
      {VERDICT_OF.map((verdict, i) => (
        <On key={i} i={i} y={LEVEL}>
          <Judged verdict={verdict} />
        </On>
      ))}
    </>
  ),
  verify: (
    <>
      {STRANDS.map((i) => (
        <g key={i}>
          <Locked i={i} />
          {i === BLOCKED && <Line i={i} width={2.5} className="stroke-block" />}
        </g>
      ))}
      <On i={BLOCKED} y={LEVEL}>
        <Judged verdict="BLOCK" hollow />
      </On>
    </>
  ),
  finish: (
    <>
      {STRANDS.map((i) =>
        i === BLOCKED ? (
          <g key={i}>
            <Locked i={i} to={LEVEL} />
            <Line i={i} to={BURNED} width={2.5} className="stroke-block" />
          </g>
        ) : (
          <g key={i}>
            <Locked i={i} to={LEVEL} />
            <Line i={i} from={LEVEL} to={SHARED} />
            <Line i={i} from={SHARED} width={2.5} />
          </g>
        ),
      )}
      <line
        x1={across(0)}
        x2={across(STRANDS.length - 1)}
        y1={SHARED}
        y2={SHARED}
        strokeWidth={1.5}
        className="stroke-block"
      />
      {STRANDS.filter((i) => i !== BLOCKED).map((i) => (
        <On key={i} i={i} y={SHARED}>
          <circle r={3} className="fill-ink-subtle" />
        </On>
      ))}
      <On i={BLOCKED} y={LEVEL}>
        <Judged verdict="BLOCK" />
      </On>
      <On i={BLOCKED} y={BURNED}>
        <Cross />
      </On>
    </>
  ),
};

interface Step {
  /** Null for what happens off the chain. */
  phase: ContractPhase | null;
  picture: keyof typeof PICTURES;
  text: string;
  who: string;
  /** Events of the contracts, as the table of events names them. */
  writes: readonly string[];
}

const STEPS: readonly Step[] = [
  {
    phase: "COMMIT",
    picture: "commit",
    text: "The operator opens a round. Each client with enough stake sends the hash of its update, before anyone shows one. From then on its stake is locked.",
    who: "The operator, then each client",
    writes: ["RoundCreated", "CommitmentRecorded"],
  },
  {
    phase: "REVEAL",
    picture: "reveal",
    text: "Each client shows which update its hash stands for; a different one is refused. A client that stays silent is never slashed for it, its stake is only held longer.",
    who: "Each client",
    writes: ["UpdateRevealed", "MissingRevealMarked"],
  },
  {
    phase: null,
    picture: "firewall",
    text: "The firewall judges the updates. A Quarantined client is left out of the merge and keeps its stake; only a Blocked client is reported.",
    who: "The firewall",
    writes: [],
  },
  {
    phase: "VERIFYING",
    picture: "verify",
    text: "The Blocked clients are reported to the contract. Each of them may appeal, and the arbiter decides. If nobody decides in time, the report is cancelled.",
    who: "The bridge (not built yet), the reported clients, the arbiter",
    writes: ["AnomalyReportProposed", "AnomalyReportAppealed", "AppealResolved"],
  },
  {
    phase: "FINALIZED",
    picture: "finish",
    text: "The round is closed and stake is free again. A slashed stake is gone: half of it is burned, half is shared out among the clients that showed an update and were not reported.",
    who: "Anyone after the time to appeal; the operator if nobody was reported",
    writes: ["SlashingFinalized", "ReportCancelled", "RoundFinalized"],
  },
];

/** The state in words, for a reader who does not see the mark. */
const IN_WORDS: Record<PhaseState, string> = {
  done: "passed",
  active: "the round is here",
  pending: "still to come",
  skipped: "skipped",
  "not-available": "not deployed",
};

export interface OnChain {
  /** The current round; null before the first one, or when it could not be read. */
  round: ChainRound | null;
  /** The chain's time in seconds. */
  now: bigint;
}

function stateOf(phase: ContractPhase, on: OnChain | undefined): PhaseState {
  if (on === undefined) return "not-available";
  const { round } = on;
  if (round === null) return "pending";
  const [own, reached] = [CONTRACT_PHASES.indexOf(phase), CONTRACT_PHASES.indexOf(round.phase)];
  if (own > reached) return "pending";
  if (round.phase === "FINALIZED") {
    if (phase === "VERIFYING" && round.report === null) return "skipped";
    if (phase === "REVEAL" && round.revealed === 0) return "skipped";
    return "done";
  }
  return own === reached ? "active" : "done";
}

function StepRow({ step, on }: { step: Step; on: OnChain | undefined }) {
  const { phase } = step;
  const state = phase === null ? undefined : stateOf(phase, on);
  const round = on?.round ?? null;
  const here = round !== null && round.phase === phase ? roundNow(round, on?.now ?? 0n) : null;
  return (
    <li
      data-state={state}
      aria-current={here === null ? undefined : "step"}
      className={cn(
        "group grid grid-cols-[96px_minmax(0,1fr)] @3xl:grid-cols-[172px_minmax(0,1fr)_328px]",
        phase === null && "bg-surface-sunken",
      )}
    >
      <div aria-hidden className="relative row-span-2 ml-1 min-h-22 w-20 @3xl:row-span-1 @3xl:w-36">
        <svg className="absolute inset-0 size-full">{PICTURES[step.picture]}</svg>
      </div>
      <div className="border-t border-border pt-3.5 pr-4 pb-2 text-base group-first:border-t-0 @3xl:pr-8 @3xl:pb-4">
        {state === undefined ? (
          <p className="text-sm font-medium">Off the chain</p>
        ) : (
          <p className="flex items-center gap-2 text-sm">
            <Station state={state} />
            <span className="font-mono font-medium">{phase}</span>
            <span className="sr-only">: {IN_WORDS[state]}</span>
          </p>
        )}
        <p className="mt-1 max-w-[80ch] text-ink-muted">{step.text}</p>
        {here !== null && round !== null && (
          <p
            className="mt-1.5 max-w-[80ch] font-medium"
            title={here.until === null ? undefined : formatTime(isoFromSeconds(here.until)).utc}
          >
            {`Round ${round.id.toString()}: ${here.text}`}
          </p>
        )}
      </div>
      <dl className="col-start-2 space-y-1 pr-4 pb-4 text-sm @3xl:col-start-3 @3xl:border-t @3xl:border-border @3xl:pt-3.5 @3xl:group-first:border-t-0">
        <div className="flex gap-3">
          <dt className="w-20 shrink-0 text-ink-muted">Who acts</dt>
          <dd className="min-w-0">{step.who}</dd>
        </div>
        <div className="flex gap-3">
          <dt className="w-20 shrink-0 text-ink-muted">On the chain</dt>
          <dd className="min-w-0">
            {step.writes.length === 0
              ? "Nothing"
              : step.writes.map((event) => (
                  <span key={event} className="block font-mono text-xs leading-5 break-words">
                    {event}
                  </span>
                ))}
          </dd>
        </div>
      </dl>
    </li>
  );
}

/** One mark of the key, on a strand of its own. */
function Mark({ children, name }: { children: ReactNode; name: string }) {
  return (
    <li className="flex items-center gap-1.5">
      <svg aria-hidden width="16" height="16" className="shrink-0">
        {children}
      </svg>
      {name}
    </li>
  );
}
const Centre = ({ children }: { children: ReactNode }) => (
  <g transform="translate(8 8)">{children}</g>
);

function MarksKey() {
  const upright = { x1: 8, x2: 8, y1: 0, y2: 16 };
  return (
    <ul
      aria-label="Marks"
      className="flex flex-wrap gap-x-5 gap-y-1.5 border-t border-border px-4 py-2.5 text-xs text-ink-muted"
    >
      <Mark name="stake is free">
        <line {...upright} strokeWidth={1.5} className="stroke-ink-subtle" />
      </Mark>
      <Mark name="stake is locked">
        <line {...upright} strokeWidth={9} className="stroke-border-strong" />
        <line {...upright} strokeWidth={7} className="stroke-surface" />
        <line {...upright} strokeWidth={1.5} className="stroke-ink-subtle" />
      </Mark>
      <Mark name="hash sent">
        <Centre>
          <Sent />
        </Centre>
      </Mark>
      <Mark name="update shown">
        <Centre>
          <Shown />
        </Centre>
      </Mark>
      {(["ALLOW", "QUARANTINE", "BLOCK"] as const).map((verdict) => (
        <Mark key={verdict} name={VERDICTS[verdict].label}>
          <Centre>
            <Judged verdict={verdict} />
          </Centre>
        </Mark>
      ))}
      <Mark name="burned">
        <Centre>
          <Cross />
        </Centre>
      </Mark>
    </ul>
  );
}

export function RoundLife({ on }: { on?: OnChain | undefined }) {
  return (
    <div className="@container">
      <ol aria-label="Phases of a round on the chain">
        {STEPS.map((step) => (
          <StepRow key={step.picture} step={step} on={on} />
        ))}
      </ol>
      <MarksKey />
    </div>
  );
}
