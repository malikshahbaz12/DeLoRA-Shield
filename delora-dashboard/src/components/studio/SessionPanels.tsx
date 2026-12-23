/**
 * The live run console's Scoreboard and Timeline tabs (I-31). Every rate and count comes from
 * GET /studio/sessions/{id}/scoreboard and /timeline; nothing is recomputed here. Solid marks are
 * excluded updates, hollow ones merged updates, as in OutcomeBars. Choosing a round, in the table or
 * on the timeline, moves the whole page to it.
 */
import { createColumnHelper } from "@tanstack/react-table";

import type { Schemas } from "../../api/client";
import { DataTable } from "../../design/primitives/DataTable";
import { Panel } from "../../design/primitives/Panel";
import { Slider } from "../../design/primitives/Slider";
import { cn } from "../../lib/cn";
import { formatCount, formatDurationMs, formatRate } from "../../lib/format";
import { VERDICT_ORDER, VERDICTS, verdictInfo } from "../../lib/verdicts";
import { CONFIDENCE, formatRange } from "../benchmarks/gates";
import { EmptyState } from "../shared/EmptyState";
import { Fact, Facts } from "../shared/Facts";
import { StatStrip, StatTile } from "../shared/StatTile";
import { VerdictBadge } from "../shared/VerdictBadge";
import { VerdictBar } from "../shared/VerdictBar";
import { OutcomeBars, OutcomeMark, outcomeOf } from "./OutcomeBars";
import { ROLE_LABEL, RoleRing } from "./RoleRing";
import type { Role } from "./studioForm";

type Scoreboard = Schemas["Scoreboard"];
type Timeline = Schemas["Timeline"];
type BoardRound = Scoreboard["rounds"][number];

const ROLES: readonly Role[] = ["malicious", "honest"];
const NOTHING_YET = "No round has run yet.";

/** Role by outcome, each role drawn as one bar on a common scale. */
function Matrix({ m, caption }: { m: Schemas["Confusion"]; caption: string }) {
  const rows = ROLES.map((role) => ({ role, ...outcomeOf(m, role) }));
  const most = Math.max(1, ...rows.map((r) => r.excluded + r.merged));
  const width = (n: number) => ({ width: `${String((n / most) * 100)}%` });
  const head = "pb-2 text-xs font-medium text-ink-muted";
  return (
    <table className="w-full text-sm" aria-label={caption}>
      <thead>
        <tr className="border-b border-border-strong">
          <th scope="col" className={cn(head, "text-left")} colSpan={2}>
            Designated role (you assigned)
          </th>
          <th scope="col" className={cn(head, "w-24 text-right")}>
            <span className="inline-flex items-center gap-1.5">
              <OutcomeMark kind="excluded" />
              Excluded
            </span>
          </th>
          <th scope="col" className={cn(head, "w-24 text-right")}>
            <span className="inline-flex items-center gap-1.5">
              <OutcomeMark kind="merged" />
              Merged
            </span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.role} className="border-b border-border last:border-0">
            <th scope="row" className="w-28 py-3 text-left font-normal">
              <RoleRing kind={r.role} showLabel />
            </th>
            <td className="py-3">
              <span aria-hidden className="flex h-3 gap-0.5">
                {r.excluded > 0 && (
                  <span
                    className="bg-ink transition-[width] duration-200"
                    style={width(r.excluded)}
                  />
                )}
                {r.merged > 0 && (
                  <span
                    className="border border-ink-subtle transition-[width] duration-200"
                    style={width(r.merged)}
                  />
                )}
              </span>
            </td>
            <td className="py-3 text-right font-mono" data-testid={`${r.role}_excluded`}>
              {formatCount(r.excluded)}
            </td>
            <td className="py-3 text-right font-mono" data-testid={`${r.role}_merged`}>
              {formatCount(r.merged)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const rate = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : formatRate(v);

const col = createColumnHelper<BoardRound>();
const roundColumns = [
  col.accessor("round_index", { header: "Round", meta: { mono: true } }),
  ...(
    [
      ["malicious_excluded", "Malicious excluded"],
      ["malicious_merged", "Malicious merged"],
      ["honest_excluded", "Honest excluded"],
      ["honest_merged", "Honest merged"],
    ] as const
  ).map(([key, header]) =>
    col.accessor((r) => r.matrix[key], {
      id: key,
      header,
      meta: { numeric: true },
      cell: (c) => formatCount(c.getValue()),
    }),
  ),
  ...(
    [
      ["precision", "Precision"],
      ["recall", "Recall"],
      ["honest_fpr", "Honest FPR"],
    ] as const
  ).map(([key, header]) =>
    col.accessor((r) => r[key] ?? null, {
      id: key,
      header,
      meta: { numeric: true },
      cell: (c) => rate(c.getValue()),
    }),
  ),
  col.accessor((r) => r.wall_ms ?? null, {
    id: "wall_ms",
    header: "Time",
    meta: { numeric: true },
    cell: (c) => formatDurationMs(c.getValue()),
  }),
];

/** More rounds than this scroll inside the table. */
const ROUND_ROWS = 12;
const ROUND_BOX_PX = 472;

/** The count behind a rate, and under it how far the rate can be trusted (ADR-008). */
function Counted({ text, count }: { text: string; count: Schemas["RateCount"] | null }) {
  return (
    <>
      {text}
      {count !== null && (
        <span className="block">{`${CONFIDENCE} interval ${formatRange(count)}`}</span>
      )}
    </>
  );
}

export function ScoreboardPanel({
  board,
  total,
  view,
  onView,
}: {
  board: Scoreboard;
  total: number;
  /** The round the page shows. */
  view: number | null;
  onView: (round: number) => void;
}) {
  if (board.rounds_completed === 0) {
    return (
      <Panel title="Scoreboard">
        <EmptyState message={NOTHING_YET} />
      </Panel>
    );
  }
  const m = board.matrix;
  const bad = outcomeOf(m, "malicious");
  const good = outcomeOf(m, "honest");
  const of = (part: number, whole: number) => `${formatCount(part)} of ${formatCount(whole)}`;
  const source = { endpoint: `GET /api/v1/studio/sessions/${board.session_id}/scoreboard` };
  return (
    <div className="space-y-6">
      <StatStrip label="Scores of the session">
        <StatTile
          label="Recall"
          value={rate(board.recall)}
          source={source}
          footnote={
            <Counted
              text={`${of(bad.excluded, bad.excluded + bad.merged)} malicious updates excluded`}
              count={board.recall_count ?? null}
            />
          }
        />
        <StatTile
          label="Precision"
          value={rate(board.precision)}
          source={source}
          footnote={
            <Counted
              text={`${of(bad.excluded, bad.excluded + good.excluded)} excluded updates malicious`}
              count={board.precision_count ?? null}
            />
          }
        />
        <StatTile
          label="Honest false-positive rate"
          value={rate(board.honest_fpr)}
          source={source}
          footnote={
            <Counted
              text={`${of(good.excluded, good.excluded + good.merged)} honest updates excluded`}
              count={board.honest_fpr_count ?? null}
            />
          }
        />
        <StatTile
          label="Time per round"
          value={formatDurationMs(board.mean_wall_ms)}
          source={source}
          footnote={`On average; the longest took ${formatDurationMs(board.max_wall_ms)}`}
        />
      </StatStrip>
      <div className="grid grid-cols-1 items-stretch gap-6 xl:grid-cols-12">
        <Panel
          className="min-w-0 xl:col-span-5"
          title="Where the updates went"
          description={`All ${formatCount(board.rounds_completed)} rounds, counted per node and round.`}
        >
          <Matrix
            m={m}
            caption={`All ${formatCount(board.rounds_completed)} rounds, counted per node and round`}
          />
          <p className="mt-4 text-xs text-ink-muted">{board.definition}</p>
          <p className="mt-2 text-xs text-ink-muted">
            The intervals treat every update as independent. Updates of one node in several rounds
            are not, so the real uncertainty is larger.
          </p>
        </Panel>
        <Panel
          className="min-w-0 xl:col-span-7"
          title="Round by round"
          description="Updates in each round, by the role you assigned."
          actions={
            <span className="flex items-center gap-4 text-xs text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <OutcomeMark kind="excluded" />
                Excluded
              </span>
              <span className="inline-flex items-center gap-1.5">
                <OutcomeMark kind="merged" />
                Merged
              </span>
            </span>
          }
        >
          <OutcomeBars rounds={board.rounds} total={total} current={view} />
        </Panel>
      </div>
      <Panel
        title="Every round"
        description="Choose a round to move the whole page to it."
        bodyClassName="px-4 pt-1 pb-2"
      >
        <DataTable
          className="-mx-4"
          label="Scoreboard per round"
          data={board.rounds}
          columns={roundColumns}
          getRowId={(r) => String(r.round_index)}
          selectedId={view === null ? null : String(view)}
          onRowActivate={(r) => {
            onView(r.round_index);
          }}
          {...(board.rounds.length > ROUND_ROWS ? { virtualHeight: ROUND_BOX_PX } : {})}
        />
      </Panel>
    </div>
  );
}

/** One node's track: a cell per round in the verdict's colour; a thin line where it took no part. */
function Track({ node, current }: { node: Timeline["nodes"][number]; current: number }) {
  return (
    <tr>
      <th scope="row" className="py-1 pr-3 text-left font-normal">
        <span className="inline-flex items-center gap-1.5 font-mono whitespace-nowrap">
          <RoleRing kind={node.designated_role} size={12} />
          {node.node_id}
        </span>
      </th>
      {node.cells.map((c) => {
        const v = c.verdict ? verdictInfo(c.verdict) : undefined;
        // A baseline comparison arm runs no firewall: the node took part, unscreened.
        const unscreened = !v && c.merged !== null;
        const words = v
          ? `${v.label}${c.submitted_id && c.submitted_id !== node.node_id ? ` (as ${c.submitted_id})` : ""}`
          : unscreened
            ? "merged without screening (no firewall)"
            : "not in this round";
        return (
          <td
            key={c.round_index}
            className={cn("px-px py-1", c.round_index === current && "bg-accent-weak")}
          >
            <span
              title={`${node.node_id}, round ${String(c.round_index)}: ${words}`}
              className={cn(
                "block h-3",
                v
                  ? "rounded-[2px]"
                  : unscreened
                    ? "rounded-[2px] border border-ink-subtle"
                    : "h-1.5 border-b border-border-strong",
              )}
              style={v ? { background: `var(${VERDICTS[v.verdict].cssVar})` } : undefined}
            />
            <span className="sr-only">{words}</span>
          </td>
        );
      })}
    </tr>
  );
}

/** The trace above the tracks: how much of each round the firewall excluded. */
function Trace({ rounds, current }: { rounds: Timeline["rounds"]; current: number }) {
  return (
    <tbody>
      <tr>
        <th scope="row" className="py-1 text-left font-normal text-ink-muted">
          Excluded
        </th>
        {rounds.map((r) => {
          const all = Object.values(r.verdict_counts).reduce((a, b) => a + b, 0);
          const excluded = all - (r.verdict_counts.ALLOW ?? 0);
          const words = `${formatCount(excluded)} of ${formatCount(all)}`;
          return (
            <td
              key={r.round_index}
              className={cn("px-px py-1", r.round_index === current && "bg-accent-weak")}
            >
              <span
                title={`Round ${String(r.round_index)}: ${words} updates excluded`}
                className="flex h-6 items-end border-b border-ink-subtle"
              >
                <span
                  className="block w-full bg-ink"
                  style={{ height: `${String((excluded / Math.max(1, all)) * 100)}%` }}
                />
              </span>
              <span className="sr-only">{words}</span>
            </td>
          );
        })}
      </tr>
    </tbody>
  );
}

function Names({ ids }: { ids: readonly string[] }) {
  return ids.length === 0 ? (
    <span className="text-ink-subtle">none</span>
  ) : (
    <span className="font-mono">{ids.join(", ")}</span>
  );
}

/** Rounds x nodes. The slider (scrubbing) picks the round the network view shows. */
export function TimelinePanel({
  timeline,
  view,
  onView,
}: {
  timeline: Timeline;
  view: number | null;
  onView: (round: number) => void;
}) {
  const rounds = timeline.rounds;
  if (rounds.length === 0) {
    return (
      <Panel title="Timeline">
        <EmptyState message={NOTHING_YET} />
      </Panel>
    );
  }
  const first = rounds[0]?.round_index ?? 0;
  const lastIdx = rounds[rounds.length - 1]?.round_index ?? 0;
  const current = view ?? lastIdx;
  const sel = rounds.find((r) => r.round_index === current);
  const groups = ROLES.map((role) => ({
    role,
    nodes: timeline.nodes.filter((n) => n.designated_role === role),
  })).filter((g) => g.nodes.length > 0);
  const seen = new Set(timeline.nodes.flatMap((n) => n.cells.map((c) => c.verdict)));
  const counts = (sel?.verdict_counts ?? {}) as Readonly<Record<string, number | undefined>>;
  // A comparison arm without the firewall has no verdicts, so there is nothing to trace.
  const screened = rounds.some((r) => Object.keys(r.verdict_counts).length > 0);
  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
      <Panel
        className="min-w-0 xl:col-span-8"
        title="Timeline"
        description={
          screened
            ? "One line per node, one cell per round; the bars show how much of a round was excluded."
            : "One line per node, one cell per round."
        }
        actions={
          <span className="flex items-center gap-3 text-sm">
            <span className="text-ink-muted">Viewing round</span>
            <Slider
              label="Viewing round"
              min={first}
              max={lastIdx}
              value={current}
              valueText={`round ${String(current)} of ${String(lastIdx)}`}
              onChange={onView}
              className="w-40"
            />
            <span className="w-6 text-right font-mono" data-testid="viewing-round">
              {current}
            </span>
          </span>
        }
      >
        <div className="relative overflow-x-auto">
          <table className="w-full table-fixed text-xs" aria-label="Verdicts per node and round">
            <thead>
              <tr>
                <th scope="col" className="w-32 py-1 text-left font-medium text-ink-muted">
                  Node
                </th>
                {rounds.map((r) => (
                  <th
                    key={r.round_index}
                    scope="col"
                    className={cn("p-0", r.round_index === current && "bg-accent-weak")}
                  >
                    <button
                      type="button"
                      aria-label={`View round ${String(r.round_index)}`}
                      aria-pressed={r.round_index === current}
                      onClick={() => {
                        onView(r.round_index);
                      }}
                      className="h-7 w-full font-mono text-ink-muted hover:text-ink aria-pressed:font-medium aria-pressed:text-accent"
                    >
                      {r.round_index}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            {screened && <Trace rounds={rounds} current={current} />}
            {groups.map((g) => (
              <tbody key={g.role}>
                <tr>
                  <th
                    scope="rowgroup"
                    colSpan={rounds.length + 1}
                    className="border-t border-border pt-2 pb-1 text-left font-medium text-ink-muted"
                  >
                    {ROLE_LABEL[g.role]}{" "}
                    <span className="font-normal">{formatCount(g.nodes.length)}</span>
                  </th>
                </tr>
                {g.nodes.map((n) => (
                  <Track key={n.node_id} node={n} current={current} />
                ))}
              </tbody>
            ))}
          </table>
        </div>
        <ul aria-label="Key" className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-muted">
          {VERDICT_ORDER.filter((v) => seen.has(v)).map((v) => (
            <li key={v} className="inline-flex items-center gap-1.5">
              <span
                aria-hidden
                className="h-3 w-5 rounded-[2px]"
                style={{ background: `var(${VERDICTS[v].cssVar})` }}
              />
              {VERDICTS[v].label}
            </li>
          ))}
          <li className="inline-flex items-center gap-1.5">
            <span aria-hidden className="w-5 border-b border-border-strong" />
            Not in this round
          </li>
        </ul>
      </Panel>
      <Panel
        className="xl:col-span-4"
        title={`Round ${String(current)}`}
        description={
          current === lastIdx ? "The latest round." : "An earlier round; the network shows it too."
        }
      >
        {sel && (
          <div className="space-y-4">
            {VERDICT_ORDER.some((v) => (counts[v] ?? 0) > 0) && (
              <div className="space-y-3">
                <VerdictBar counts={counts} />
                <ul className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
                  {VERDICT_ORDER.filter((v) => (counts[v] ?? 0) > 0).map((v) => (
                    <li key={v} className="inline-flex items-center gap-2">
                      <VerdictBadge verdict={v} size="sm" />
                      <span className="font-mono">{formatCount(counts[v])}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <Facts>
              <Fact name="Time" mono>
                {formatDurationMs(sel.wall_ms)}
              </Fact>
              <Fact name="Joined">
                <Names ids={sel.added} />
              </Fact>
              <Fact name="Left">
                <Names ids={sel.removed} />
              </Fact>
              <Fact name="Changed">
                <Names ids={sel.changed} />
              </Fact>
            </Facts>
          </div>
        )}
      </Panel>
    </div>
  );
}
