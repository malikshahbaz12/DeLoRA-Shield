/**
 * StrandTable: a round that is on the chain, with a strand for each client that runs through its
 * phases from left to right: the hash it sent, the update it showed, what the firewall said, the
 * report, and what became of its stake. The marks are those of the explanation (RoundLife.tsx):
 * a strand in a sleeve is locked stake, one that turns red is reported, a cross ends a burned one.
 * A strand is drawn as far as the chain has confirmed it; dots show the way that is left.
 *
 * It is a table, so every cell also says in words what its mark shows.
 */
import type { ReactNode } from "react";
import { Link } from "react-router";

import { cn } from "../../lib/cn";
import { formatCount, formatHash, formatToken, tokenUnits } from "../../lib/format";
import { Station } from "../shared/Station";
import { VerdictBadge } from "../shared/VerdictBadge";
import {
  phaseState,
  strandOf,
  type LedgerClient,
  type LedgerDetail,
  type LedgerPhase,
  type Strand,
} from "./ledger";
import { Cross, Judged, Sent, Shown, SLEEVE_PX } from "./marks";

/** In a row the words stand on top and the strand runs below them; the marks stand under them. */
const STRAND_Y = 36;
const MARK_X = 14;

/** ahead: not there yet. grown: free again, and more than before. */
type Look = "none" | "ahead" | "free" | "grown" | "locked" | "reported";

function Piece({ from, to, look }: { from: number; to: number | string; look: Look }) {
  if (look === "none") return null;
  const at = { x1: from, x2: to, y1: STRAND_Y, y2: STRAND_Y };
  if (look === "ahead") {
    return (
      <line
        {...at}
        strokeWidth={1.5}
        strokeDasharray="1 5"
        strokeLinecap="round"
        className="stroke-ink-subtle"
      />
    );
  }
  if (look === "free" || look === "grown") {
    return (
      <line {...at} strokeWidth={look === "grown" ? 2.5 : 1.5} className="stroke-ink-subtle" />
    );
  }
  return (
    <>
      <line {...at} strokeWidth={SLEEVE_PX} className="stroke-border-strong" />
      <line {...at} strokeWidth={SLEEVE_PX - 2} className="stroke-surface" />
      <line
        {...at}
        strokeWidth={look === "reported" ? 2.5 : 1.5}
        className={look === "reported" ? "stroke-block" : "stroke-ink-subtle"}
      />
    </>
  );
}

function Cell({
  before,
  after,
  mark,
  sunken = false,
  children,
}: {
  before: Look;
  after: Look;
  mark?: ReactNode;
  /** Off the chain. */
  sunken?: boolean;
  children?: ReactNode;
}) {
  return (
    <td className={cn("relative h-12 p-0 align-top", sunken && "bg-surface-sunken")}>
      <svg aria-hidden className="absolute inset-0 size-full">
        <Piece from={0} to={MARK_X} look={before} />
        <Piece from={MARK_X} to="100%" look={after} />
        {mark !== undefined && mark !== null && (
          <g transform={`translate(${String(MARK_X)} ${String(STRAND_Y)})`}>
            <g className="animate-fade">{mark}</g>
          </g>
        )}
      </svg>
      <div className="relative flex h-6 items-center pt-1 pl-2 text-xs whitespace-nowrap">
        {children}
      </div>
    </td>
  );
}

/** A hash in short; on a public network it opens in the explorer. */
function Reference({
  value,
  kind,
  explorer,
  name,
}: {
  value: string;
  kind: "tx" | "address";
  explorer: string | null;
  name: string;
}) {
  const text = <span className="font-mono">{formatHash(value)}</span>;
  if (explorer === null) return <span title={value}>{text}</span>;
  return (
    <a
      href={`${explorer}/${kind}/${value}`}
      target="_blank"
      rel="noreferrer"
      title={value}
      aria-label={`Explorer: ${name}`}
    >
      {text}
    </a>
  );
}

/** "133.333", and exactly when pointed at. */
function Amount({ value }: { value: string }) {
  const { text, exact } = formatToken(tokenUnits(value), "");
  return (
    <span className="tabular" title={text === exact ? undefined : exact}>
      {text}
    </span>
  );
}

function Stake({ c, end }: { c: LedgerClient; end: Strand["end"] }) {
  if (c.stake_before === null) return <span className="text-ink-muted">—</span>;
  const changed = c.stake_after !== null && c.stake_after !== c.stake_before;
  return (
    <span className={cn(end === "burned" && "font-medium text-block")}>
      <Amount value={c.stake_before} />
      {changed && (
        <>
          <span aria-hidden> → </span>
          <span className="sr-only"> before, now </span>
          <Amount value={c.stake_after ?? "0"} />
        </>
      )}
      {end === "held" && <span className="text-ink-muted">, held longer</span>}
      {end === "open" && c.commit_tx !== null && <span className="text-ink-muted"> locked</span>}
    </span>
  );
}

function Row({
  c,
  round,
  phases,
  explorer,
  clientHref,
}: {
  c: LedgerClient;
  round: LedgerDetail;
  phases: Record<LedgerPhase, ReturnType<typeof phaseState>>;
  explorer: string | null;
  clientHref: (client: string) => string;
}) {
  const s = strandOf(c, round);
  const out = !s.committed && phases.commit === "done"; // it took no part
  const idle: Look = out ? "none" : "ahead";
  const locked: Look = s.committed ? "locked" : idle;
  const shown = s.revealed === true;
  // The strand goes on behind the firewall only when the round has left the reveals.
  const judged: Look = s.committed && phases.reveal === "done" ? "locked" : idle;
  const beyond = phases.report === "pending" ? idle : judged;
  const under: Look = s.reported ? "reported" : beyond;
  const last: Look = s.end === "open" ? (s.reported ? "reported" : beyond) : under;
  return (
    <tr className="border-t border-border first:border-t-0">
      <th scope="row" className="h-12 p-0 pr-3 pl-4 text-left align-top font-normal">
        <Link
          to={clientHref(c.client_id)}
          title={c.client_id}
          className="block max-w-[32ch] truncate pt-1 font-mono text-sm leading-5"
        >
          {c.client_id}
        </Link>
        <span className="block text-xs leading-4 text-ink-muted">
          {c.address === null ? (
            "no wallet yet"
          ) : (
            <Reference
              value={c.address}
              kind="address"
              explorer={explorer}
              name={`address of ${c.client_id}`}
            />
          )}
        </span>
      </th>
      <Cell before={out ? "none" : "free"} after={locked} mark={s.committed ? <Sent /> : null}>
        {c.commit_tx !== null ? (
          <Reference
            value={c.commit_tx}
            kind="tx"
            explorer={explorer}
            name={`commitment of ${c.client_id}`}
          />
        ) : (
          <span className="text-ink-muted">{out ? "Took no part" : "Not yet"}</span>
        )}
      </Cell>
      <Cell before={locked} after={shown ? "locked" : judged} mark={shown ? <Shown /> : null}>
        {c.revealed_sha256 !== null ? (
          <span title={c.revealed_sha256} className="font-mono">
            {formatHash(c.revealed_sha256)}
          </span>
        ) : (
          <span className={cn(s.revealed === false && s.committed ? "text-ink" : "text-ink-muted")}>
            {out ? "—" : s.revealed === false && s.committed ? "Not shown" : "Not yet"}
          </span>
        )}
      </Cell>
      <Cell before={judged} after={judged} mark={<Judged verdict={c.verdict} />} sunken>
        <span className="-ml-1.5">
          <VerdictBadge verdict={c.verdict} size="sm" quiet />
        </span>
      </Cell>
      <Cell
        before={beyond}
        after={under}
        mark={s.reported ? <Judged verdict="BLOCK" hollow /> : null}
      >
        {s.reported ? (
          <span className="font-medium text-block">{c.appealed ? "Appealed" : "Reported"}</span>
        ) : (
          <span className="sr-only">not reported</span>
        )}
      </Cell>
      <Cell
        before={last}
        after={
          s.end === "burned"
            ? "none"
            : s.end === "free"
              ? c.gained === null
                ? "free"
                : "grown"
              : s.end === "held"
                ? "locked"
                : idle
        }
        mark={
          s.end === "burned" ? (
            <Cross />
          ) : s.end === "free" ? (
            <circle r={3} className="fill-ink-subtle" />
          ) : null
        }
      >
        <Stake c={c} end={s.end} />
      </Cell>
    </tr>
  );
}

const PHASES: readonly { phase: LedgerPhase; label: string; width: string }[] = [
  { phase: "commit", label: "Commit", width: "16%" },
  { phase: "reveal", label: "Reveal", width: "17%" },
  { phase: "firewall", label: "Firewall", width: "15%" },
  { phase: "report", label: "Report", width: "13%" },
  { phase: "stake", label: "Stake", width: "18%" },
];

const IN_WORDS = {
  done: "done",
  active: "under way",
  pending: "still to come",
  skipped: "nothing to do",
  "not-available": "not available",
} as const;

/** One short fact under the name of a phase. */
function fact(phase: LedgerPhase, r: LedgerDetail): string {
  switch (phase) {
    case "commit":
      return `${formatCount(r.committed)} of ${formatCount(r.clients)}`;
    case "reveal":
      return r.committed === 0 ? "—" : `${formatCount(r.revealed)} of ${formatCount(r.committed)}`;
    case "firewall":
      return "off the chain";
    case "report":
      if (r.reported > 0) return `${formatCount(r.reported)} reported`;
      return r.phase === "finalized" ? "nobody" : "—";
    case "stake":
      return "in DLORA";
  }
}

export function StrandTable({
  round,
  now,
  explorer,
  clientHref,
}: {
  round: LedgerDetail;
  /** The chain's time in ms. */
  now: number;
  explorer: string | null;
  clientHref: (client: string) => string;
}) {
  const phases = Object.fromEntries(
    PHASES.map(({ phase }) => [phase, phaseState(round, phase, now)]),
  ) as Record<LedgerPhase, ReturnType<typeof phaseState>>;
  return (
    <div className="relative max-h-[720px] scroll-pt-10 overflow-auto border-y border-border">
      <table className="w-full min-w-[740px] table-fixed border-collapse text-base">
        <caption className="sr-only">
          The clients of the round, from their commitment to their stake
        </caption>
        <colgroup>
          <col />
          {PHASES.map((p) => (
            <col key={p.phase} style={{ width: p.width }} />
          ))}
        </colgroup>
        <thead className="sticky top-0 z-10 bg-surface">
          <tr className="border-b border-border-strong">
            <th
              scope="col"
              className="px-4 pt-3 pb-2 text-left align-bottom text-xs font-medium text-ink-muted"
            >
              Client
            </th>
            {PHASES.map(({ phase, label }, i) => {
              const state = phases[phase];
              const next = PHASES[i + 1];
              const off = phase === "firewall";
              return (
                <th
                  key={phase}
                  scope="col"
                  aria-current={state === "active" ? "step" : undefined}
                  data-state={state}
                  className={cn(
                    "relative p-0 pt-3 pb-2 text-left align-bottom font-normal",
                    off && "bg-surface-sunken",
                  )}
                >
                  <span
                    aria-hidden
                    className={cn(
                      "absolute top-5 border-t",
                      i === 0 ? "left-3.5" : "left-0",
                      next === undefined ? "w-3.5" : "right-0",
                      state === "pending" ? "border-dashed border-border-strong" : "border-ink",
                    )}
                  />
                  <span className="relative ml-1.5 block h-4 w-4">
                    {!off && <Station state={state} />}
                  </span>
                  <span className="mt-1.5 block pl-2 text-sm font-medium">
                    {label}
                    <span className="sr-only">: {IN_WORDS[state]}</span>
                  </span>
                  <span className="block truncate pl-2 text-xs text-ink-muted tabular">
                    {fact(phase, round)}
                  </span>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {round.client_rows.map((c) => (
            <Row
              key={c.client_id}
              c={c}
              round={round}
              phases={phases}
              explorer={explorer}
              clientHref={clientHref}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
