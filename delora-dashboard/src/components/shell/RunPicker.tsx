/**
 * The run picker: every run the console holds, by experiment. Three columns read from left to
 * right: the experiments with their number of runs, the runs of one experiment with their settings
 * under each other, and the rounds of one run with a small trace of how the round went.
 *
 * Typing searches all runs (lib/runSearch.ts); the experiments then show how many runs match. The
 * search box keeps the focus. Up and Down move in a column, Left and Right between the columns,
 * Enter opens. On a narrow screen one column is shown at a time.
 */
import { Check, ChevronLeft, ChevronRight, Search } from "lucide-react";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from "react";

import type { ApiError, Schemas } from "../../api/client";
import { useClients, useExperiments, useRetryFailed, useRound, useRounds } from "../../api/queries";
import { useRunNames } from "../../app/useRunNames";
import type { ShellRound, ShellRun } from "../../app/useShellRun";
import { cn } from "../../lib/cn";
import { formatCount, formatDate, formatMoment, formatShare, plural } from "../../lib/format";
import { LIVE_GROUP } from "../../lib/runName";
import { findRuns, groupRuns, runRows, type RunGroup, type RunRow } from "../../lib/runSearch";
import { VERDICTS } from "../../lib/verdicts";
import { TraceThumb } from "../charts/TraceThumb";
import { ErrorState } from "../shared/ErrorState";
import { KeyHints } from "../shared/KeyHints";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { VerdictBar, verdictParts } from "../shared/VerdictBar";
import { Skeleton } from "../../design/primitives/Skeleton";

/** More matches than this are not a choice any more: one more word shortens the list. */
export const MAX_SHOWN = 200;
/** A pointer that only passes over a row does not change the preview. */
const HOVER_MS = 90;
/** The preview asks the API when the reader stays on a run, not for every run passed on the way. */
const PREVIEW_MS = 150;
const PAGE_STEP = 10;

type Column = "experiments" | "runs" | "rounds";
const COLUMNS: readonly Column[] = ["experiments", "runs", "rounds"];

/** How the updates of a session, a live run or a quick run were made; "" while it is not known. */
function modeText({ run, name }: RunRow): string {
  if (name.folder) return "";
  if (name.group === LIVE_GROUP) return "Live nodes";
  if (run.last_run_utc === null) return "";
  return run.lab_mode === "synthetic" ? "Fast preview" : "Real training";
}
const when = (r: RunRow) =>
  r.name.folder ? formatDate(r.run.last_run_utc) : formatMoment(r.run.last_run_utc);
const title = (r: RunRow) => (r.text === "" ? r.name.group : r.text);

/** Follows `value` once it has stayed the same for `ms`. */
function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => {
      setSettled(value);
    }, ms);
    return () => {
      window.clearTimeout(t);
    };
  }, [value, ms]);
  return settled;
}

const newestRound = (rounds: readonly ShellRound[]) =>
  (rounds.filter((r) => r.result_available).at(-1) ?? rounds.at(-1))?.round_id;

export function RunPicker({
  id,
  shell,
  onDone,
}: {
  id: string;
  shell: ShellRun;
  onDone: () => void;
}) {
  const experiments = useExperiments();
  const names = useRunNames(experiments.data?.items ?? []);
  const [query, setQuery] = useState("");
  const [column, setColumn] = useState<Column>("runs");
  const [activeId, setActiveId] = useState(shell.exp);
  const [activeRound, setActiveRound] = useState<string | null>(null);
  const ids = useId();
  const input = useRef<HTMLInputElement>(null);

  const rows = useMemo(
    () => runRows(experiments.data?.items ?? [], names),
    [experiments.data, names],
  );
  const groups = useMemo(() => groupRuns(findRuns(rows, query)), [rows, query]);
  const searching = query.trim() !== "";
  const found = groups.flatMap((g) => g.rows);
  const active = found.find((r) => r.run.id === activeId) ?? found[0];
  const group = groups.find((g) => g.group === active?.name.group);
  // Without a search one experiment is shown; a search shows its matches in all of them.
  const listed = searching ? found : (group?.rows ?? []);
  const shown = listed.slice(0, MAX_SHOWN);

  // The rounds of the run the reader has stopped at.
  const settledId = useSettled(active?.run.id ?? null, PREVIEW_MS);
  const roundsOf = useRounds(settledId);
  const rounds =
    settledId !== null && settledId === active?.run.id ? roundsOf.data?.items : undefined;
  const wanted =
    activeRound ?? (active?.run.id === shell.exp ? shell.round : null) ?? newestRound(rounds ?? []);
  const round = rounds?.find((r) => r.round_id === wanted) ?? rounds?.at(-1);

  const choose = (row: RunRow | undefined) => {
    if (row === undefined) return;
    setActiveId(row.run.id);
    setActiveRound(null);
  };
  const chooseGroup = (g: RunGroup | undefined) => {
    choose(g?.rows.find((r) => r.run.id === shell.exp) ?? g?.rows[0]);
  };
  const open = (row: RunRow | undefined, roundId?: string) => {
    if (row === undefined) return;
    onDone();
    shell.open(row.run.id, roundId);
  };

  const step = (by: number) => {
    const move = <T,>(list: readonly T[], at: number, to: (item: T | undefined) => void) => {
      if (list.length === 0) return;
      const next = Math.abs(by) === 1 ? at + by + list.length : at + by;
      to(
        list[
          Math.abs(by) === 1 ? next % list.length : Math.max(0, Math.min(list.length - 1, next))
        ],
      );
    };
    if (column === "experiments")
      move(
        groups,
        groups.findIndex((g) => g === group),
        chooseGroup,
      );
    else if (column === "runs")
      move(
        shown,
        shown.findIndex((r) => r === active),
        choose,
      );
    else
      move(rounds ?? [], rounds?.findIndex((r) => r === round) ?? 0, (r) => {
        if (r !== undefined) setActiveRound(r.round_id);
      });
  };
  const turn = (by: -1 | 1) => {
    const to = COLUMNS[COLUMNS.indexOf(column) + by];
    if (to === undefined || (to === "rounds" && (rounds?.length ?? 0) === 0)) return;
    setColumn(to);
    if (to === "rounds" && round !== undefined) setActiveRound(round.round_id);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    const box = e.currentTarget;
    const caret = box.selectionStart === box.selectionEnd ? box.selectionStart : null;
    if (e.key === "ArrowDown") step(1);
    else if (e.key === "ArrowUp") step(-1);
    else if (e.key === "PageDown") step(PAGE_STEP);
    else if (e.key === "PageUp") step(-PAGE_STEP);
    // In the text Left and Right move the caret; at its ends they change the column.
    else if (e.key === "ArrowRight" && (column !== "runs" || caret === box.value.length)) turn(1);
    else if (e.key === "ArrowLeft" && (column !== "runs" || caret === 0)) turn(-1);
    else if (e.key === "Enter" && column === "experiments") turn(1);
    else if (e.key === "Enter") open(active, column === "rounds" ? round?.round_id : undefined);
    else return;
    e.preventDefault();
  };

  const optionId = (of: Column, id: string) => `${ids}-${of}-${id}`;
  const activeOption =
    active === undefined
      ? undefined
      : column === "experiments"
        ? optionId("experiments", active.name.group)
        : column === "runs"
          ? optionId("runs", active.run.id)
          : round && optionId("rounds", round.round_id);
  const total = plural(rows.length, "run");

  return (
    <div
      id={id}
      className="flex h-[min(560px,calc(100vh-72px))] w-[min(1000px,calc(100vw-16px))] flex-col"
    >
      <div className="flex shrink-0 items-center gap-2 border-b border-border px-4">
        <Search aria-hidden className="size-4 shrink-0 text-ink-muted" />
        <input
          ref={input}
          role="combobox"
          aria-label="Search runs"
          aria-expanded="true"
          aria-autocomplete="list"
          aria-controls={COLUMNS.map((c) => `${ids}-${c}`).join(" ")}
          aria-activedescendant={activeOption}
          autoComplete="off"
          spellCheck={false}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setColumn("runs");
            setActiveRound(null);
            // An empty box is back at the run on screen; a search begins at its best match.
            setActiveId(e.target.value.trim() === "" ? shell.exp : null);
          }}
          onKeyDown={onKeyDown}
          placeholder="Search runs, for example backdoor 40 seed 3"
          className="h-12 min-w-0 flex-1 bg-transparent text-md text-ink outline-none placeholder:text-ink-subtle"
        />
        <p
          role="status"
          aria-label="Matches"
          className="shrink-0 text-sm whitespace-nowrap text-ink-muted tabular"
        >
          {searching ? `${formatCount(found.length)} of ${total}` : total}
        </p>
      </div>
      <div className="flex min-h-0 flex-1 divide-x divide-border">
        <Experiments
          groups={groups}
          active={group}
          here={column === "experiments"}
          id={`${ids}-experiments`}
          optionId={(g) => optionId("experiments", g)}
          className={cn("min-[1000px]:w-52", column !== "experiments" && "max-[999px]:hidden")}
          onChoose={(g) => {
            chooseGroup(g);
            setColumn("runs");
            input.current?.focus();
          }}
        />
        <Runs
          groups={searching ? groups : group === undefined ? [] : [group]}
          shown={shown}
          searching={searching}
          hidden={listed.length - shown.length}
          active={active}
          current={shell.exp}
          here={column === "runs"}
          id={`${ids}-runs`}
          optionId={(id) => optionId("runs", id)}
          pending={experiments.isPending}
          error={experiments.data === undefined ? experiments.error : null}
          query={query}
          className={cn("min-w-0 flex-1", column !== "runs" && "max-[999px]:hidden")}
          onBack={() => {
            setColumn("experiments");
            input.current?.focus();
          }}
          onPoint={choose}
          onOpen={open}
        />
        <Rounds
          row={active}
          rounds={rounds}
          failed={roundsOf.isError}
          active={round}
          here={column === "rounds"}
          id={`${ids}-rounds`}
          optionId={(id) => optionId("rounds", id)}
          className={cn("min-[1000px]:w-80", column !== "rounds" && "max-[999px]:hidden")}
          onPoint={(r) => {
            setActiveRound(r.round_id);
          }}
          onOpen={(r) => {
            open(active, r.round_id);
          }}
        />
      </div>
      <KeyHints
        className="max-[999px]:hidden"
        hints={[
          [["↑", "↓"], "move"],
          [["←", "→"], "experiments, runs, rounds"],
          [["Enter"], "open"],
          [["Esc"], "close"],
        ]}
      />
    </div>
  );
}

/** Brings the active option into view: its neighbours on both sides at first, then only as needed. */
function useInView(active: string | undefined): Ref<HTMLDivElement> {
  const list = useRef<HTMLDivElement>(null);
  const first = useRef(true);
  useEffect(() => {
    if (active === undefined) return;
    document
      .getElementById(active)
      ?.scrollIntoView({ block: first.current ? "center" : "nearest" });
    first.current = false;
  }, [active]);
  return list;
}

/** Calls back once the pointer has stayed on a row. */
function usePointing<T>(onPoint: (item: T) => void) {
  const timer = useRef(0);
  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
    },
    [],
  );
  return (item: T) => ({
    onMouseEnter: () => {
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => {
        onPoint(item);
      }, HOVER_MS);
    },
    onMouseLeave: () => {
      window.clearTimeout(timer.current);
    },
    // The search box keeps the focus.
    onMouseDown: (e: { preventDefault: () => void }) => {
      e.preventDefault();
    },
  });
}

/** An option's ground: where the keyboard is, or only the choice this column stands at. */
const ground = (chosen: boolean, here: boolean) =>
  chosen ? (here ? "bg-accent-weak" : "bg-surface-sunken") : "hover:bg-surface-sunken";

function Experiments({
  groups,
  active,
  here,
  id,
  optionId,
  className,
  onChoose,
}: {
  groups: readonly RunGroup[];
  active: RunGroup | undefined;
  here: boolean;
  id: string;
  optionId: (group: string) => string;
  className: string;
  onChoose: (g: RunGroup) => void;
}) {
  const list = useInView(active && optionId(active.group));
  return (
    <div
      ref={list}
      id={id}
      role="listbox"
      aria-label="Experiments"
      className={cn("w-full shrink-0 overflow-y-auto p-2", className)}
    >
      {groups.map((g) => (
        // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/interactive-supports-focus -- options stay unfocused; the search box drives them via aria-activedescendant
        <div
          key={g.group}
          id={optionId(g.group)}
          role="option"
          aria-selected={g === active}
          onMouseDown={(e) => {
            e.preventDefault();
          }}
          onClick={() => {
            onChoose(g);
          }}
          className={cn(
            "flex h-8 cursor-pointer items-center justify-between gap-2 rounded-sm px-2 text-sm",
            ground(g === active, here),
            g === active && "font-medium",
          )}
        >
          <span className={cn("truncate", g.folder && "font-mono")} title={g.group}>
            {g.group}
          </span>
          <span className="shrink-0 text-xs font-normal text-ink-muted tabular">
            <Say>, </Say>
            {formatCount(g.rows.length)}
            <Say>{g.rows.length === 1 ? " run" : " runs"}</Say>
          </span>
        </div>
      ))}
    </div>
  );
}

/** Read out but not shown: the heads of the columns say it to the eye. */
const Say = ({ children }: { children: string }) => <span className="sr-only">{children}</span>;

/** One setting of a run, under its column; read out with its name ("seed 3"). */
function Cell({
  value,
  before = "",
  after = "",
}: {
  value: ReactNode;
  before?: string;
  after?: string;
}) {
  return (
    <span className={cn("text-right", WIDE)}>
      {value !== null && value !== "" && (
        <>
          <Say>{`, ${before}`}</Say>
          {value}
          {after !== "" && <Say>{after}</Say>}
        </>
      )}
    </span>
  );
}

/** What it is, attackers, α, seed, rounds, last round; the last two stay when there is no room. */
const RUN_COLUMNS =
  "grid grid-cols-[minmax(0,1fr)_3.5rem_7.5rem] items-center gap-x-3 pr-2 pl-7 " +
  "sm:grid-cols-[minmax(0,1fr)_4.25rem_2rem_2.25rem_3.5rem_8.5rem]";
const WIDE = "max-sm:hidden";
/** The names of the columns, over a list whose rows are inset by the same 8 px. */
const PANE_HEAD = "shrink-0 border-b border-border px-2 py-2 text-xs text-ink-muted";

function Runs({
  groups,
  shown,
  searching,
  hidden,
  active,
  current,
  here,
  id,
  optionId,
  pending,
  error,
  query,
  className,
  onBack,
  onPoint,
  onOpen,
}: {
  groups: readonly RunGroup[];
  shown: readonly RunRow[];
  searching: boolean;
  /** Matches that the list has no room for. */
  hidden: number;
  active: RunRow | undefined;
  current: string | null;
  here: boolean;
  id: string;
  optionId: (id: string) => string;
  pending: boolean;
  /** Why the list of runs is not there. */
  error: ApiError | null;
  query: string;
  className: string;
  onBack: () => void;
  onPoint: (r: RunRow) => void;
  onOpen: (r: RunRow) => void;
}) {
  const list = useInView(active && optionId(active.run.id));
  const pointing = usePointing(onPoint);
  const retry = useRetryFailed();
  const visible = new Set(shown);
  const only = searching ? undefined : groups[0]?.group;
  return (
    <div className={cn("flex min-h-0 flex-col", className)}>
      <button
        type="button"
        onClick={onBack}
        className="flex h-9 shrink-0 items-center gap-1 border-b border-border px-3 text-sm text-accent min-[1000px]:hidden"
      >
        <ChevronLeft aria-hidden className="size-4" />
        All experiments
      </button>
      <div aria-hidden className={PANE_HEAD}>
        <div className={cn(RUN_COLUMNS, "[&>span:not(:first-child)]:text-right")}>
          <span className="truncate">{only ?? "Best matches"}</span>
          <span className={WIDE}>Attackers</span>
          <span className={WIDE}>α</span>
          <span className={WIDE}>Seed</span>
          <span>Rounds</span>
          <span>Last round</span>
        </div>
      </div>
      {error !== null && (
        <div className="px-4">
          <ErrorState error={error} onRetry={retry} />
        </div>
      )}
      <div
        ref={list}
        id={id}
        role="listbox"
        aria-label={only === undefined ? "Runs" : `Runs of ${only}`}
        className="min-h-0 flex-1 overflow-y-auto p-2"
      >
        {pending &&
          Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="mx-2 my-2.5 h-3" />)}
        {groups.map((g) => {
          const rows = g.rows.filter((r) => visible.has(r));
          if (rows.length === 0) return null;
          return (
            <div key={g.group} role="group" aria-label={g.group} className="mb-2 last:mb-0">
              {searching && (
                <div
                  aria-hidden
                  className={cn(
                    "px-2 py-1 text-xs font-medium text-ink-muted",
                    g.folder && "font-mono",
                  )}
                >
                  {g.group}
                </div>
              )}
              {rows.map((r) => (
                // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/interactive-supports-focus -- see Experiments
                <div
                  key={r.run.id}
                  id={optionId(r.run.id)}
                  role="option"
                  aria-selected={r === active}
                  title={r.run.id}
                  {...pointing(r)}
                  onClick={() => {
                    onOpen(r);
                  }}
                  className={cn(
                    RUN_COLUMNS,
                    "relative h-8 cursor-pointer rounded-sm text-sm text-ink tabular",
                    ground(r === active, here),
                  )}
                >
                  {r.run.id === current && (
                    <Check aria-hidden className="absolute left-2 size-4 text-accent" />
                  )}
                  <span className={cn("truncate", r.name.what === "" && "font-mono")}>
                    {r.name.what === "" ? r.name.group : r.name.what}
                    {r.name.clients !== null && `, ${formatCount(r.name.clients)} clients`}
                    {r.name.rest.length > 0 && `, ${r.name.rest.join(", ")}`}
                  </span>
                  {r.name.folder ? (
                    <>
                      <Cell
                        value={r.name.attackers === null ? null : formatShare(r.name.attackers)}
                        after=" attackers"
                      />
                      <Cell value={r.name.alpha} before="α " />
                      <Cell value={r.name.seed} before="seed " />
                    </>
                  ) : (
                    <span className={cn("col-span-3 text-right text-ink-muted", WIDE)}>
                      <Say>, </Say>
                      {modeText(r)}
                    </span>
                  )}
                  <span className="text-right">
                    <Say>, </Say>
                    {formatCount(r.run.round_count)}
                    <Say>{r.run.round_count === 1 ? " round, " : " rounds, "}</Say>
                  </span>
                  <span className="text-right whitespace-nowrap text-ink-muted">
                    {when(r)}
                    {r.run.id === current && <Say>, on screen</Say>}
                  </span>
                </div>
              ))}
            </div>
          );
        })}
        {hidden > 0 && (
          <p className="px-2 py-2 text-sm text-ink-muted">
            {formatCount(hidden)} more match. Add a word to shorten the list.
          </p>
        )}
        {!pending && error === null && shown.length === 0 && (
          <p className="px-2 py-6 text-base text-ink-muted">
            No run matches “{query}”. Search by attack, share of attackers, α, seed, the name of a
            session or a live run, day or id.
          </p>
        )}
      </div>
    </div>
  );
}

const THUMB_WIDTH = 288;

function Rounds({
  row,
  rounds,
  failed,
  active,
  here,
  id,
  optionId,
  className,
  onPoint,
  onOpen,
}: {
  row: RunRow | undefined;
  rounds: readonly Schemas["RoundSummary"][] | undefined;
  failed: boolean;
  active: Schemas["RoundSummary"] | undefined;
  here: boolean;
  id: string;
  optionId: (id: string) => string;
  className: string;
  onPoint: (r: Schemas["RoundSummary"]) => void;
  onOpen: (r: Schemas["RoundSummary"]) => void;
}) {
  const list = useInView(active && optionId(active.round_id));
  const pointing = usePointing(onPoint);
  const exp = rounds === undefined || active?.result_available !== true ? null : row?.run.id;
  const detail = useRound(exp, active?.round_id);
  const clients = useClients(exp, active?.round_id);
  if (row === undefined) return <div className={cn("hidden min-[1000px]:block", className)} />;
  return (
    <div className={cn("flex min-h-0 w-full shrink-0 flex-col", className)}>
      <div className="shrink-0 space-y-2 border-b border-border p-4">
        <p className="text-base font-medium text-balance">{title(row)}</p>
        <p className="font-mono text-xs break-all text-ink-muted">{row.run.id}</p>
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-muted">
          {row.run.source === "imported" && <ReplayTag />}
          {row.run.simulated && <SimulatedTag />}
          {modeText(row) !== "" && <span>{modeText(row)}</span>}
          {row.run.model != null && <span>Model {row.run.model}</span>}
        </p>
        {/* The heights are kept, so the rounds below do not move while the trace loads. */}
        <div className="flex h-18 items-end">
          {detail.data !== undefined && clients.data !== undefined ? (
            <TraceThumb
              result={detail.data.result}
              clients={clients.data.items}
              width={THUMB_WIDTH}
            />
          ) : exp != null && !detail.isError && !clients.isError ? (
            <Skeleton className="h-full w-full" />
          ) : null}
        </div>
        <p className="flex h-5 items-center gap-3 text-sm">
          {active !== undefined &&
            verdictParts(active.verdict_counts ?? {}).map((p) => {
              const { icon: Icon, label, text } = VERDICTS[p.verdict];
              return (
                <span key={p.verdict} className="flex items-center gap-1 whitespace-nowrap">
                  <Icon aria-hidden className={cn("size-4", text)} />
                  <span className="tabular">{`${formatCount(p.n)} ${label.toLowerCase()}`}</span>
                </span>
              );
            })}
        </p>
      </div>
      <div aria-hidden className={cn(PANE_HEAD, "flex gap-3 pr-11 pl-4")}>
        <span className="flex-1">Round</span>
        <span>Clients</span>
      </div>
      <div
        ref={list}
        id={id}
        role="listbox"
        aria-label={`Rounds of ${title(row)}`}
        className="min-h-0 flex-1 overflow-y-auto p-2"
      >
        {failed && (
          <p className="px-2 py-2 text-sm text-ink-muted">The rounds of this run did not load.</p>
        )}
        {rounds?.map((r) => (
          // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/interactive-supports-focus -- see Experiments
          <div
            key={r.round_id}
            id={optionId(r.round_id)}
            role="option"
            aria-selected={r === active}
            {...pointing(r)}
            onClick={() => {
              onOpen(r);
            }}
            className={cn(
              "flex h-8 cursor-pointer items-center gap-3 rounded-sm px-2 text-sm",
              ground(r === active, here),
            )}
          >
            <span className="shrink-0 font-mono">{r.round_id}</span>
            <Say>: </Say>
            {r.verdict_counts ? (
              <VerdictBar counts={r.verdict_counts} className="min-w-0 flex-1 bg-transparent" />
            ) : (
              <span className="flex-1 text-ink-muted">no verdicts</span>
            )}
            <span className="w-8 shrink-0 text-right text-ink-muted tabular">
              <Say>, </Say>
              {formatCount(r.n_clients)}
              <Say> clients</Say>
            </span>
            <ChevronRight aria-hidden className="size-4 shrink-0 text-ink-subtle" />
          </div>
        ))}
      </div>
    </div>
  );
}
