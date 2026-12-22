/* eslint-disable jsx-a11y/no-noninteractive-element-to-interactive-role -- a native table with the grid pattern: arrow keys move between cells */
/**
 * AttackMatrix (P5-10): clients by rounds. A cell is the engine's verdict (icon and word); above
 * the verdicts, each round's column carries what the API measured for that round. With the ground
 * truth shown, attackers come first and carry the dashed ring the Studio uses for "malicious":
 * a role is never drawn in a verdict colour (ADR-006).
 *
 * Keyboard: one Tab stop; the arrow keys, Home and End move between verdicts; Enter opens the client.
 */
import { useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router";

import { cn } from "../../lib/cn";
import { formatRate } from "../../lib/format";
import { verdictInfo } from "../../lib/verdicts";
import { ProvenanceTooltip, type Provenance } from "../shared/ProvenanceTooltip";
import { VerdictBadge } from "../shared/VerdictBadge";
import { RoleRing } from "../studio/RoleRing";
import { attackLabel, type AttackRound, type MatrixRow } from "./attackModel";

type Metric = "recall" | "honest_fpr" | "asr" | "cta";
const METRICS: { key: Metric; label: string; help: string; truth: boolean }[] = [
  { key: "recall", label: "Attackers caught", help: "Recall", truth: true },
  { key: "honest_fpr", label: "Honest flagged", help: "False-positive rate", truth: true },
  { key: "asr", label: "Attack success", help: "On the merged model", truth: false },
  { key: "cta", label: "Clean accuracy", help: "On the merged model", truth: false },
];

export interface AttackMatrixProps {
  rounds: readonly AttackRound[];
  rows: readonly MatrixRow[];
  selectedRound: string | null;
  showTruth: boolean;
  onSelectRound: (roundId: string) => void;
  /** Link to one client in one round. */
  clientHref: (roundId: string, clientId: string) => string;
  source: Provenance;
}

const STICKY = "sticky left-0 z-10 bg-surface";

export function AttackMatrix({
  rounds,
  rows,
  selectedRound,
  showTruth,
  onSelectRound,
  clientHref,
  source,
}: AttackMatrixProps) {
  const table = useRef<HTMLTableElement>(null);
  const [active, setActive] = useState({ row: 0, col: 0 });
  const exists = (r: number, c: number) => rows[r]?.cells[c] !== undefined;
  // The Tab stop must be a cell that exists: a client can be absent from a round.
  const firstRow = rows.findIndex((r) => r.cells.some((c) => c !== undefined));
  const firstCol = rows[firstRow]?.cells.findIndex((c) => c !== undefined) ?? 0;
  const stop = exists(active.row, active.col) ? active : { row: firstRow, col: firstCol };

  const focusCell = (row: number, col: number) => {
    setActive({ row, col });
    table.current
      ?.querySelector<HTMLElement>(`[data-cell="${String(row)}:${String(col)}"]`)
      ?.focus();
  };

  const onKeyDown = (e: KeyboardEvent, row: number, col: number) => {
    const step = (dr: number, dc: number) => {
      let r = row + dr;
      let c = col + dc;
      while (r >= 0 && r < rows.length && c >= 0 && c < rounds.length) {
        if (exists(r, c)) return { r, c };
        r += dr;
        c += dc;
      }
      return null;
    };
    const present = rounds.map((_, c) => c).filter((c) => exists(row, c));
    const edge = (c: number | undefined) => (c === undefined ? null : { r: row, c });
    const targets: Partial<Record<string, { r: number; c: number } | null>> = {
      ArrowUp: step(-1, 0),
      ArrowDown: step(1, 0),
      ArrowLeft: step(0, -1),
      ArrowRight: step(0, 1),
      Home: edge(present[0]),
      End: edge(present.at(-1)),
    };
    if (!(e.key in targets)) return;
    e.preventDefault();
    const to = targets[e.key];
    if (to) focusCell(to.r, to.c);
  };

  const metrics = METRICS.filter(
    (m) => (showTruth || !m.truth) && rounds.some((r) => r[m.key] !== null),
  );
  const column = (roundId: string) => cn("px-2", roundId === selectedRound && "bg-accent-weak");

  return (
    <div className="overflow-x-auto">
      <table
        ref={table}
        role="grid"
        aria-label="Verdict of each client in each round"
        className="min-w-full border-separate border-spacing-0 text-sm"
      >
        <thead>
          <tr>
            <th scope="col" className={cn(STICKY, "h-9 min-w-56 px-4 text-left font-medium")}>
              Client
            </th>
            {rounds.map((r) => (
              <th
                key={r.round_id}
                scope="col"
                aria-label={r.round_id}
                className={cn(column(r.round_id), "h-9 min-w-32 text-left font-medium")}
              >
                <button
                  type="button"
                  aria-pressed={r.round_id === selectedRound}
                  title="Select this round"
                  onClick={() => {
                    onSelectRound(r.round_id);
                  }}
                  className="rounded-sm px-1 font-mono text-sm hover:underline"
                >
                  {r.round_id}
                </button>
              </th>
            ))}
            {/* takes the spare width, so few rounds keep their column width */}
            <td aria-hidden className="w-full" />
          </tr>
          {metrics.map((m) => (
            <tr key={m.key}>
              <th
                scope="row"
                className={cn(STICKY, "h-7 px-4 text-left font-normal whitespace-nowrap")}
              >
                {m.label} <span className="text-xs text-ink-muted">· {m.help}</span>
              </th>
              {rounds.map((r) => (
                <td key={r.round_id} className={cn(column(r.round_id), "h-7")}>
                  <span className="px-1 font-mono tabular">
                    {r[m.key] === null ? (
                      <span className="text-ink-muted" title="Not measured in this round">
                        —
                      </span>
                    ) : (
                      <ProvenanceTooltip source={source}>{formatRate(r[m.key])}</ProvenanceTooltip>
                    )}
                  </span>
                </td>
              ))}
              <td aria-hidden />
            </tr>
          ))}
        </thead>
        <tbody>
          {rows.map((row, ri) => (
            <tr key={row.clientId}>
              <th
                scope="row"
                className={cn(STICKY, "h-9 border-t border-border px-4 text-left font-normal")}
              >
                <span className="flex items-center gap-2 whitespace-nowrap">
                  <span className="font-mono">{row.clientId}</span>
                  {row.attack !== null && (
                    <span className="inline-flex items-center gap-1 text-xs text-ink-muted">
                      <RoleRing kind="malicious" size={12} />
                      {attackLabel(row.attack)}
                    </span>
                  )}
                </span>
              </th>
              {rounds.map((r, ci) => {
                const cell = row.cells[ci];
                const asleep = showTruth && row.attack !== null && cell?.attacking === false;
                return (
                  <td
                    key={r.round_id}
                    className={cn(column(r.round_id), "h-9 border-t border-border")}
                  >
                    {cell === undefined ? (
                      <span className="px-1 text-ink-muted" title="Did not take part">
                        —
                      </span>
                    ) : (
                      <Link
                        to={clientHref(r.round_id, row.clientId)}
                        data-cell={`${String(ri)}:${String(ci)}`}
                        tabIndex={stop.row === ri && stop.col === ci ? 0 : -1}
                        onFocus={() => {
                          setActive({ row: ri, col: ci });
                        }}
                        onKeyDown={(e) => {
                          onKeyDown(e, ri, ci);
                        }}
                        aria-label={`${verdictInfo(cell.verdict)?.label ?? cell.verdict}${asleep ? " asleep" : ""}: ${row.clientId}, ${r.round_id}`}
                        className="inline-flex items-center rounded-sm no-underline"
                      >
                        <VerdictBadge verdict={cell.verdict} size="sm" />
                        {asleep && (
                          <span className="text-xs whitespace-pre text-ink-muted">{" asleep"}</span>
                        )}
                      </Link>
                    )}
                  </td>
                );
              })}
              <td aria-hidden className="border-t border-border" />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
