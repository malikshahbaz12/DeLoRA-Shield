/* eslint-disable jsx-a11y/no-noninteractive-element-to-interactive-role -- a native table with the grid pattern: arrow keys move between cells */
/**
 * AttackMatrix (P5-10): clients by rounds, under a strip with one trace per round. A cell is the
 * engine's verdict; above the verdicts, each round's column carries what the API measured for that
 * round. With the ground truth shown, attackers come first, under their own heading, and carry the
 * dashed ring the Studio uses for "malicious": a role is never drawn in a verdict colour (ADR-006).
 * Allowed is written quietly, so what the firewall stopped stands out.
 *
 * The width of a column follows the number of rounds (attackModel.ts, matrixLayout). A few rounds
 * show each score on a ruler; twenty show an icon each, with a key under the matrix, and the
 * numbers of the shown round stand in a column of their own at the right.
 *
 * Pointing at a client marks it in every round's trace, and pointing at a trace marks the client's
 * row. Keyboard: one Tab stop; the arrow keys, Home and End move between verdicts; Enter opens the
 * client.
 */
import {
  memo,
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { Link } from "react-router";

import { cn } from "../../lib/cn";
import { formatCount, formatOf, formatRate, formatScore } from "../../lib/format";
import { scoreField } from "../../lib/scoreFields";
import { verdictInfo, VERDICT_ORDER, VERDICTS, type Verdict } from "../../lib/verdicts";
import { shortNames } from "../charts/plot";
import { LineRuler, Ruler, ScoreCell } from "../charts/ScoreScale";
import { useWidth } from "../charts/useWidth";
import { ProvenanceTooltip, type Provenance } from "../shared/ProvenanceTooltip";
import { VerdictBadge } from "../shared/VerdictBadge";
import { Mark2D } from "../spectral/Shapes2D";
import { RoleRing } from "../studio/RoleRing";
import {
  attackLabel,
  matrixLayout,
  runScore,
  scoreThreshold,
  tapePlaces,
  type AttackCell,
  type AttackRound,
  type CellForm,
  type MatrixRow,
  type RunScore,
} from "./attackModel";
import { TapeRound, TapeScale, type PointedClient } from "./RunTape";

type Metric = "recall" | "honest_fpr" | "asr" | "cta";
const METRICS: {
  key: Metric;
  label: string;
  help: string;
  truth: boolean;
  /** The count behind the rate, and what was counted. */
  count?: { key: "recall_count" | "honest_fpr_count"; one: string };
}[] = [
  {
    key: "recall",
    label: "Attackers caught",
    help: "recall",
    truth: true,
    count: { key: "recall_count", one: "attacker" },
  },
  {
    key: "honest_fpr",
    label: "Honest flagged",
    help: "false-positive rate",
    truth: true,
    count: { key: "honest_fpr_count", one: "honest client" },
  },
  { key: "asr", label: "Attack success", help: "merged model", truth: false },
  { key: "cta", label: "Clean accuracy", help: "merged model", truth: false },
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
  /** Where attack success and clean accuracy come from. */
  measured: Provenance;
}

const STICKY = "sticky left-0 z-10 bg-surface";
/** A full round name needs this much; narrower columns carry its number. */
const NAME_PX = 88;
/** A ruler cell from this width on has room for the word "asleep" beside the verdict. */
const ASLEEP_PX = 280;
/** A client the simulator will make attack later. */
const isAsleep = (cell: AttackCell | undefined, attack: string | null, showTruth: boolean) =>
  showTruth && attack !== null && cell?.attacking === false;

/** Scrolls a box sideways, just far enough to show the part between two places in it. */
function scrollToShow(el: HTMLElement, left: number, right: number) {
  if (left < el.scrollLeft) el.scrollLeft = left;
  else if (right > el.scrollLeft + el.clientWidth) el.scrollLeft = right - el.clientWidth;
}

const attackingIn = (round: AttackRound) => round.clients.filter((c) => c.attacking).length;

/** A wide cell: words, a ruler and a number, in the same places in every row of the column. */
function Parts({
  words,
  ruler,
  number,
  roomy = false,
}: {
  words: ReactNode;
  ruler: ReactNode;
  number: ReactNode;
  /** More room for the words: a verdict with "asleep" beside it. */
  roomy?: boolean;
}) {
  return (
    <>
      <span className={cn("shrink-0", roomy ? "w-38" : "w-26")}>{words}</span>
      <span className="flex min-w-4 flex-1">{ruler}</span>
      <span className="w-12 shrink-0 text-right font-mono text-sm text-ink tabular">{number}</span>
    </>
  );
}

/** One rate of one round. Its text is the rate alone; the count stands beside it or behind it. */
function RateCell({
  form,
  value,
  count,
  source,
}: {
  form: CellForm;
  value: number | null;
  count: string | null;
  source: Provenance;
}) {
  if (value === null) {
    return (
      <span
        className={cn("block px-2 text-ink-muted", form === "icon" && "px-0 text-center")}
        title="Not measured in this round"
      >
        —
      </span>
    );
  }
  const rate = formatRate(value);
  if (form === "ruler") {
    return (
      <span className="flex items-center gap-2 px-2">
        <Parts
          words={<span className="text-xs text-ink-muted tabular">{count}</span>}
          ruler={<Ruler value={value} max={1} color="var(--ds-ink-subtle)" className="flex-1" />}
          number={<ProvenanceTooltip source={source}>{rate}</ProvenanceTooltip>}
        />
      </span>
    );
  }
  const title = count === null ? rate : `${rate}, ${count}`;
  if (form === "icon") {
    return (
      <span title={title} className="flex h-4.5 items-end justify-center">
        {value === 0 ? (
          // An empty bar would look like the dash of a rate nobody measured.
          <span aria-hidden className="font-mono text-xs text-ink-muted">
            {formatCount(value)}
          </span>
        ) : (
          <span aria-hidden className="flex h-4.5 w-2 items-end border-b border-border-strong">
            <span className="w-full bg-ink-subtle" style={{ height: `${String(value * 100)}%` }} />
          </span>
        )}
        <span className="sr-only">{rate}</span>
      </span>
    );
  }
  return (
    <span
      title={title}
      className={cn("block px-2 font-mono tabular", form === "score" && "text-xs")}
    >
      <ProvenanceTooltip source={source}>{rate}</ProvenanceTooltip>
    </span>
  );
}

/** A verdict as its mark: what passed is a small grey dot, what was stopped has its shape. */
function VerdictMark({ verdict }: { verdict: Verdict }) {
  const passed = verdict === "ALLOW";
  return (
    <svg width={16} height={16} aria-hidden className="block shrink-0">
      <Mark2D
        verdict={verdict}
        x={8}
        y={8}
        r={passed ? 2.5 : 6}
        fill={passed ? "var(--ds-ink-subtle)" : `var(${VERDICTS[verdict].cssVar})`}
        stroke="none"
      />
    </svg>
  );
}

/** The verdict, as a word where the column has room for one: what a cell's link shows. */
function Verdict({
  cell,
  form,
  asleep,
  says,
}: {
  cell: AttackCell;
  form: CellForm;
  asleep: boolean;
  /** The word "asleep" fits; otherwise a dotted line stands under the verdict. */
  says: boolean;
}) {
  return (
    <>
      <span
        className={cn(asleep && !says && "border-b border-dotted border-ink-subtle")}
        data-asleep={asleep || undefined}
      >
        {form === "word" || form === "ruler" ? (
          <VerdictBadge verdict={cell.verdict} size="sm" quiet />
        ) : (
          <>
            <VerdictMark verdict={cell.verdict} />
            <span className="sr-only">{VERDICTS[cell.verdict].label}</span>
          </>
        )}
      </span>
      {asleep && says && <span className="text-xs whitespace-pre text-ink-muted">{" asleep"}</span>}
    </>
  );
}

/**
 * The score beside the verdict, where the column has room for it. It stands over the cell's link
 * and not in it: a link's name must hold all of its text (WCAG 2.5.3), and "Quarantined:
 * client-04, round-000" is a better name without a number in it.
 */
function CellScore({
  cell,
  round,
  form,
  score,
  roomy,
}: {
  cell: AttackCell;
  round: AttackRound;
  form: CellForm;
  score: RunScore | null;
  roomy: boolean;
}) {
  if (score === null || (form !== "ruler" && form !== "score")) return null;
  const value = round.score_key === score.key ? cell.score : null;
  if (form === "score") {
    return (
      <span className="pointer-events-none absolute inset-y-0 left-8.5 flex items-center font-mono text-xs text-ink tabular">
        {formatScore(value)}
      </span>
    );
  }
  return (
    <span className="pointer-events-none absolute inset-0 flex items-center gap-2 px-2">
      <Parts
        words={null}
        roomy={roomy}
        ruler={
          <LineRuler
            value={value}
            max={score.max}
            threshold={scoreThreshold(round)}
            verdict={cell.verdict}
            className="flex-1"
          />
        }
        number={formatScore(value)}
      />
    </span>
  );
}

interface RowProps {
  row: MatrixRow;
  index: number;
  rounds: readonly AttackRound[];
  form: CellForm;
  width: number;
  /** The client column is narrow: the attack's name stands in the ring's title. */
  short: boolean;
  score: RunScore | null;
  /** The column of the shown round, -1 when a single round needs no mark. */
  marked: number;
  selected: number;
  withScores: boolean;
  showTruth: boolean;
  /** The column of the grid's one Tab stop, if it is in this row. */
  stop: number | null;
  pointed: boolean;
  clientHref: AttackMatrixProps["clientHref"];
  onPoint: (client: string | null, round: string | null) => void;
  onActive: (row: number, col: number) => void;
  onKeyDown: (e: KeyboardEvent, row: number, col: number) => void;
}

/** Memoised: a run of 20 rounds has up to 1,200 cells, and the pointer moves over them. */
const Row = memo(function Row({
  row,
  index,
  rounds,
  form,
  width,
  short,
  score,
  marked,
  selected,
  withScores,
  showTruth,
  stop,
  pointed,
  clientHref,
  onPoint,
  onActive,
  onKeyDown,
}: RowProps) {
  const ground = cn("group-hover:bg-surface-sunken", pointed && "bg-surface-sunken");
  const height = form === "icon" ? "h-7" : "h-9";
  const shown = row.cells[selected];
  const shownRound = rounds[selected];
  const says = form === "word" || width >= ASLEEP_PX;
  return (
    <tr
      className="group"
      data-pointed={pointed || undefined}
      onMouseLeave={() => {
        onPoint(null, null);
      }}
    >
      <th
        scope="row"
        className={cn(
          STICKY,
          height,
          "border-t border-border pr-4 pl-6 text-left font-normal",
          ground,
        )}
        onMouseEnter={() => {
          onPoint(row.clientId, null);
        }}
      >
        <span className="flex items-center gap-2 whitespace-nowrap">
          <span className="font-mono">{row.clientId}</span>
          {row.attack !== null && (
            <span
              className="inline-flex items-center gap-1 text-xs text-ink-muted"
              title={short ? attackLabel(row.attack) : undefined}
            >
              <RoleRing kind="malicious" size={12} />
              {!short && attackLabel(row.attack)}
            </span>
          )}
        </span>
      </th>
      {rounds.map((r, c) => {
        const cell = row.cells[c];
        const asleep = isAsleep(cell, row.attack, showTruth);
        return (
          <td
            key={r.round_id}
            className={cn(
              height,
              "border-t border-border p-0",
              c === marked && "bg-accent-weak",
              ground,
            )}
            onMouseEnter={() => {
              onPoint(row.clientId, r.round_id);
            }}
          >
            {cell === undefined ? (
              <span
                className={cn("block px-2 text-ink-muted", form === "icon" && "px-0 text-center")}
                title={r.clients.length === 0 ? "No verdict yet" : "Did not take part"}
              >
                —
              </span>
            ) : (
              <span className="relative block">
                <Link
                  to={clientHref(r.round_id, row.clientId)}
                  data-cell={`${String(index)}:${String(c)}`}
                  tabIndex={stop === c ? 0 : -1}
                  onFocus={() => {
                    onActive(index, c);
                    onPoint(row.clientId, r.round_id);
                  }}
                  onBlur={() => {
                    onPoint(null, null);
                  }}
                  onKeyDown={(e) => {
                    onKeyDown(e, index, c);
                  }}
                  aria-label={`${verdictInfo(cell.verdict)?.label ?? cell.verdict}${asleep ? " asleep" : ""}: ${row.clientId}, ${r.round_id}`}
                  title={
                    score === null || cell.score === null || form === "ruler" || form === "score"
                      ? undefined
                      : `${scoreField(score.key).label} ${formatScore(cell.score)}`
                  }
                  className={cn(
                    "flex items-center rounded-sm no-underline focus-visible:-outline-offset-2",
                    height,
                    form === "icon" ? "justify-center" : "px-2",
                  )}
                >
                  <Verdict cell={cell} form={form} asleep={asleep} says={says} />
                </Link>
                <CellScore cell={cell} round={r} form={form} score={score} roomy={asleep && says} />
              </span>
            )}
          </td>
        );
      })}
      {withScores && (
        <td className={cn("border-t border-border pr-6 pl-6 text-right font-mono tabular", ground)}>
          {shown !== undefined && shownRound !== undefined && score !== null && (
            <ScoreCell
              wide
              value={shownRound.score_key === score.key ? shown.score : null}
              threshold={scoreThreshold(shownRound)}
              max={score.max}
              verdict={shown.verdict}
            />
          )}
        </td>
      )}
    </tr>
  );
});

/** What the marks mean, where the cells have no room for words. */
function Marks({
  rounds,
  icons,
  attackers,
  asleep,
}: {
  rounds: readonly AttackRound[];
  icons: boolean;
  attackers: boolean;
  asleep: boolean;
}) {
  const present = new Set(rounds.flatMap((r) => r.clients.map((c) => c.verdict)));
  if (!icons && !attackers) return null;
  return (
    <ul
      aria-label="Marks"
      className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-border px-6 py-2 text-xs"
    >
      {icons &&
        VERDICT_ORDER.filter((v) => present.has(v)).map((v) => (
          <li key={v} className="flex items-center gap-1.5">
            <VerdictMark verdict={v} />
            {VERDICTS[v].label}
          </li>
        ))}
      {asleep && (
        <li className="flex items-center gap-2">
          <span aria-hidden className="w-4 border-b border-dotted border-ink-subtle" />
          Not attacking yet
        </li>
      )}
      {attackers && (
        <li className="flex items-center gap-2">
          <span aria-hidden className="h-0.75 w-4 bg-ink" />
          Attacker in the simulation, under each trace
        </li>
      )}
    </ul>
  );
}

export function AttackMatrix({
  rounds,
  rows,
  selectedRound,
  showTruth,
  onSelectRound,
  clientHref,
  source,
  measured,
}: AttackMatrixProps) {
  const [box, width] = useWidth<HTMLDivElement>(670);
  const table = useRef<HTMLTableElement>(null);
  const [active, setActive] = useState({ row: 0, col: 0 });
  const [pointed, setPointed] = useState<PointedClient | null>(null);

  const score = useMemo(() => runScore(rounds), [rounds]);
  const places = useMemo(() => tapePlaces(rounds), [rounds]);
  const layout = useMemo(
    () => matrixLayout(width, rounds.length, score !== null),
    [width, rounds.length, score],
  );
  const { form } = layout;
  const names = useMemo(() => shortNames(rounds.map((r) => r.round_id)).names, [rounds]);
  const short = layout.round < NAME_PX;
  const narrow = layout.client < 200;

  const exists = useCallback((r: number, c: number) => rows[r]?.cells[c] !== undefined, [rows]);
  // The Tab stop must be a cell that exists: a client can be absent from a round.
  const firstRow = rows.findIndex((r) => r.cells.some((c) => c !== undefined));
  const firstCol = rows[firstRow]?.cells.findIndex((c) => c !== undefined) ?? 0;
  const stop = exists(active.row, active.col) ? active : { row: firstRow, col: firstCol };

  const onActive = useCallback((row: number, col: number) => {
    setActive({ row, col });
  }, []);
  const onPoint = useCallback((client: string | null, round: string | null) => {
    setPointed((was) => {
      if (client === null) return null;
      return was?.client === client && was.round === round ? was : { client, round };
    });
  }, []);
  const onKeyDown = useCallback(
    (e: KeyboardEvent, row: number, col: number) => {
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
      if (!to) return;
      setActive({ row: to.r, col: to.c });
      table.current
        ?.querySelector<HTMLElement>(`[data-cell="${String(to.r)}:${String(to.c)}"]`)
        ?.focus();
    },
    [rows, rounds, exists],
  );

  const selected = rounds.findIndex((r) => r.round_id === selectedRound);
  const shown = rounds[selected];
  const several = rounds.length > 1;
  const marked = several ? selected : -1;
  const total = layout.client + layout.round * rounds.length + layout.scores;

  // Where the matrix is wider than the page, the shown round is brought into view.
  useLayoutEffect(() => {
    const el = box.current;
    if (el === null || selected < 0) return;
    const left = selected * layout.round;
    const right = layout.client + left + layout.round;
    scrollToShow(el, left, right);
  }, [box, selected, layout]);

  const metrics = METRICS.filter(
    (m) => (showTruth || !m.truth) && rounds.some((r) => r[m.key] !== null),
  );
  const attacking = rounds.map(attackingIn);
  const wakes = showTruth && new Set(attacking).size > 1;
  const attackers = rows.filter((r) => r.attack !== null).length;
  // Two groups only when both exist; otherwise one body without a heading.
  const groups =
    attackers > 0 && attackers < rows.length
      ? [
          { name: "Attackers", from: 0, rows: rows.slice(0, attackers) },
          { name: "Honest clients", from: attackers, rows: rows.slice(attackers) },
        ]
      : [{ name: null, from: 0, rows }];
  const asleep = rows.some((r) => r.cells.some((c) => isAsleep(c, r.attack, showTruth)));
  const column = (c: number) => cn("p-0", c === marked && "bg-accent-weak");
  const label = "border-t border-border pr-4 pl-6 text-left font-normal whitespace-nowrap";
  const withScores = layout.scores > 0;
  const icons = form === "icon" || form === "score";

  // The scale names the threshold of the shown round, or of the last one that has scores.
  const scaled =
    score === null
      ? undefined
      : shown?.score_key === score.key
        ? shown
        : rounds.findLast((r) => r.score_key === score.key);
  const readRound = pointed?.round ?? shown?.round_id;
  const readout =
    pointed === null || readRound === undefined
      ? null
      : {
          client: pointed.client,
          round: readRound,
          value:
            rounds
              .find((r) => r.round_id === readRound)
              ?.clients.find((c) => c.client_id === pointed.client)?.score ?? null,
        };

  return (
    <>
      <div ref={box} className="relative overflow-x-auto">
        <table
          ref={table}
          role="grid"
          aria-label="Verdict of each client in each round"
          className="table-fixed border-separate border-spacing-0 text-sm"
          style={{ width: total > width + 1 ? total : "100%" }}
        >
          <colgroup>
            <col style={{ width: layout.client }} />
            {rounds.map((r) => (
              <col key={r.round_id} style={{ width: layout.round }} />
            ))}
            {withScores && <col style={{ width: layout.scores }} />}
          </colgroup>
          <thead>
            <tr>
              <th
                scope="col"
                className={cn(STICKY, "h-9 pr-4 pl-6 text-left text-xs font-medium text-ink-muted")}
              >
                {rows.length > 0 ? "Client" : "Rate"}
              </th>
              {rounds.map((r, c) => (
                <th
                  key={r.round_id}
                  scope="col"
                  aria-label={r.round_id}
                  className={cn(
                    column(c),
                    "h-9 font-medium",
                    form === "icon" ? "text-center" : "px-1 text-left",
                  )}
                >
                  <button
                    type="button"
                    aria-label={r.round_id}
                    aria-pressed={r.round_id === selectedRound}
                    title={short ? `${r.round_id}: select this round` : "Select this round"}
                    onClick={() => {
                      onSelectRound(r.round_id);
                    }}
                    className={cn(
                      "rounded-sm font-mono hover:underline",
                      short ? "text-xs" : "text-sm",
                      form === "icon" ? "px-0" : "px-1",
                    )}
                  >
                    {short ? names[c] : r.round_id}
                  </button>
                </th>
              ))}
              {withScores && (
                <th
                  scope="col"
                  aria-label={`Scores of ${shown?.round_id ?? ""}`}
                  className="h-9 pr-6 pl-6 text-right text-xs font-medium whitespace-nowrap text-ink-muted"
                >
                  Scores of <span className="font-mono text-ink">{shown?.round_id}</span>
                </th>
              )}
            </tr>
            {score !== null && scaled !== undefined && (
              <tr>
                <th scope="row" className={cn(STICKY, "border-t border-border p-0")}>
                  <TapeScale score={score} round={scaled} pointed={readout} />
                </th>
                {rounds.map((r, c) => (
                  <td key={r.round_id} className={cn(column(c), "border-t border-border")}>
                    <TapeRound
                      index={c}
                      round={r}
                      score={score}
                      width={layout.round}
                      places={places}
                      showTruth={showTruth}
                      pointed={pointed?.client ?? null}
                      onPoint={onPoint}
                    />
                  </td>
                ))}
                {withScores && <td aria-hidden className="border-t border-border" />}
              </tr>
            )}
            {wakes && (
              <tr>
                <th scope="row" className={cn(STICKY, label, "h-7")}>
                  Attacking <span className="text-xs text-ink-muted">(clients)</span>
                </th>
                {attacking.map((n, c) => (
                  <td
                    key={rounds[c]?.round_id}
                    className={cn(
                      column(c),
                      "h-7 border-t border-border font-mono tabular",
                      form === "icon" ? "text-center text-xs" : "px-2",
                      n === 0 && "text-ink-muted",
                    )}
                  >
                    {formatCount(n)}
                  </td>
                ))}
                {withScores && (
                  <td className="h-7 border-t border-border pr-6 text-right font-mono tabular">
                    {formatCount(attacking[selected])}
                  </td>
                )}
              </tr>
            )}
            {metrics.map((m) => {
              const countOf = (r: AttackRound) => {
                const count = m.count === undefined ? null : r[m.count.key];
                return count === null
                  ? null
                  : { short: formatOf(count), long: formatOf(count, m.count?.one) };
              };
              const own = shown === undefined ? null : countOf(shown);
              const from = m.truth ? source : measured;
              return (
                <tr key={m.key}>
                  <th
                    scope="row"
                    title={narrow ? m.help : undefined}
                    className={cn(STICKY, label, "h-7 overflow-hidden text-ellipsis")}
                  >
                    {m.label}
                    {!narrow && <span className="text-xs text-ink-muted"> ({m.help})</span>}
                  </th>
                  {rounds.map((r, c) => (
                    <td key={r.round_id} className={cn(column(c), "h-7 border-t border-border")}>
                      <RateCell
                        form={form}
                        value={r[m.key]}
                        count={(form === "ruler" ? countOf(r)?.short : countOf(r)?.long) ?? null}
                        source={from}
                      />
                    </td>
                  ))}
                  {withScores && (
                    <td className="h-7 border-t border-border pr-6 text-right whitespace-nowrap">
                      {own !== null && (
                        <span className="mr-3 text-xs text-ink-muted tabular">{own.short}</span>
                      )}
                      <span className="font-mono tabular">
                        {shown === undefined || shown[m.key] === null ? (
                          "—"
                        ) : (
                          <ProvenanceTooltip source={from}>
                            {formatRate(shown[m.key])}
                          </ProvenanceTooltip>
                        )}
                      </span>
                    </td>
                  )}
                </tr>
              );
            })}
          </thead>
          {groups.map((g) => (
            <tbody key={g.name ?? "all"}>
              {g.name !== null && (
                <tr>
                  <th
                    scope="rowgroup"
                    className={cn(
                      STICKY,
                      "h-9 border-t border-border-strong pr-4 pl-6 text-left align-bottom text-xs font-medium whitespace-nowrap",
                    )}
                  >
                    <span className="block pb-1.5">
                      {g.name}{" "}
                      <span className="font-normal text-ink-muted">
                        {formatCount(g.rows.length)}
                      </span>
                    </span>
                  </th>
                  {rounds.map((r, c) => (
                    <td
                      key={r.round_id}
                      aria-hidden
                      className={cn(column(c), "border-t border-border-strong")}
                    >
                      {form === "ruler" && score !== null && scoreThreshold(r) !== null && (
                        <span className="flex h-9 items-center gap-2 px-2">
                          <Parts
                            words={null}
                            ruler={
                              <LineRuler
                                value={null}
                                max={score.max}
                                threshold={scoreThreshold(r)}
                                verdict="ALLOW"
                                className="flex-1"
                              />
                            }
                            number={null}
                          />
                        </span>
                      )}
                    </td>
                  ))}
                  {withScores && (
                    <td aria-hidden className="border-t border-border-strong pr-6 pl-6">
                      {score !== null && shown !== undefined && scoreThreshold(shown) !== null && (
                        <ScoreCell
                          wide
                          lineOnly
                          value={null}
                          threshold={scoreThreshold(shown)}
                          max={score.max}
                          verdict="ALLOW"
                        />
                      )}
                    </td>
                  )}
                </tr>
              )}
              {g.rows.map((row, i) => {
                const index = g.from + i;
                return (
                  <Row
                    key={row.clientId}
                    row={row}
                    index={index}
                    rounds={rounds}
                    form={form}
                    width={layout.round}
                    short={layout.client < 200}
                    score={score}
                    marked={marked}
                    selected={selected}
                    withScores={withScores}
                    showTruth={showTruth}
                    stop={stop.row === index ? stop.col : null}
                    pointed={pointed?.client === row.clientId}
                    clientHref={clientHref}
                    onPoint={onPoint}
                    onActive={onActive}
                    onKeyDown={onKeyDown}
                  />
                );
              })}
            </tbody>
          ))}
        </table>
      </div>
      <Marks
        rounds={rounds}
        icons={icons}
        attackers={score !== null && showTruth && attackers > 0}
        asleep={asleep && (icons || (form === "ruler" && layout.round < ASLEEP_PX))}
      />
    </>
  );
}
