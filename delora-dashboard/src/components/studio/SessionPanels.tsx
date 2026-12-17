/**
 * The live run console's Scoreboard and Timeline tabs (I-31). Every number comes from
 * GET /studio/sessions/{id}/scoreboard and /timeline; nothing is recomputed here.
 */
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatCount, formatDurationMs, formatRate } from "../../lib/format";
import { VERDICTS, verdictInfo } from "../../lib/verdicts";
import { RoleRing } from "./RoleRing";

type Scoreboard = Schemas["Scoreboard"];
type Timeline = Schemas["Timeline"];

function Matrix({ m, caption }: { m: Schemas["Confusion"]; caption: string }) {
  const cell = "border border-border px-3 py-2 text-right font-mono";
  return (
    <table className="border-collapse text-sm" aria-label={caption}>
      <caption className="mb-1 text-left text-xs text-ink-muted">{caption}</caption>
      <thead>
        <tr>
          <th scope="col" className="px-3 py-2 text-left font-medium">
            Designated role (you assigned)
          </th>
          <th scope="col" className="px-3 py-2 text-right font-medium">
            Excluded
          </th>
          <th scope="col" className="px-3 py-2 text-right font-medium">
            Merged
          </th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row" className="px-3 py-2 text-left font-normal">
            <RoleRing kind="malicious" showLabel />
          </th>
          <td className={cell} data-testid="malicious_excluded">
            {formatCount(m.malicious_excluded)}
          </td>
          <td className={cell} data-testid="malicious_merged">
            {formatCount(m.malicious_merged)}
          </td>
        </tr>
        <tr>
          <th scope="row" className="px-3 py-2 text-left font-normal">
            <RoleRing kind="honest" showLabel />
          </th>
          <td className={cell} data-testid="honest_excluded">
            {formatCount(m.honest_excluded)}
          </td>
          <td className={cell} data-testid="honest_merged">
            {formatCount(m.honest_merged)}
          </td>
        </tr>
      </tbody>
    </table>
  );
}

const rate = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : formatRate(v);

export function ScoreboardPanel({ board }: { board: Scoreboard }) {
  if (board.rounds_completed === 0) {
    return <p className="text-sm text-ink-muted">No round has run yet.</p>;
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-8">
        <Matrix
          m={board.matrix}
          caption={`All ${formatCount(board.rounds_completed)} rounds, counted per node and round`}
        />
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
          <dt className="text-ink-muted">Precision</dt>
          <dd className="text-right font-mono" data-testid="precision">
            {rate(board.precision)}
          </dd>
          <dt className="text-ink-muted">Recall</dt>
          <dd className="text-right font-mono" data-testid="recall">
            {rate(board.recall)}
          </dd>
          <dt className="text-ink-muted">Honest false-positive rate</dt>
          <dd className="text-right font-mono" data-testid="honest-fpr">
            {rate(board.honest_fpr)}
          </dd>
          <dt className="text-ink-muted">Time per round (mean / max)</dt>
          <dd className="text-right font-mono">
            {formatDurationMs(board.mean_wall_ms)} / {formatDurationMs(board.max_wall_ms)}
          </dd>
        </dl>
      </div>
      <p className="max-w-prose text-xs text-ink-muted">{board.definition}</p>
      <table className="w-full border-collapse text-sm" aria-label="Scoreboard per round">
        <thead>
          <tr className="border-b border-border text-left">
            {[
              "Round",
              "Malicious excluded",
              "Malicious merged",
              "Honest excluded",
              "Honest merged",
              "Precision",
              "Recall",
              "Honest FPR",
              "Time",
            ].map((h, i) => (
              <th
                key={h}
                scope="col"
                className={cn("px-2 py-1 font-medium", i > 0 && "text-right")}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {board.rounds.map((r) => (
            <tr key={r.round_index} className="border-b border-border">
              <td className="px-2 py-1 font-mono">{r.round_index}</td>
              {[
                formatCount(r.matrix.malicious_excluded),
                formatCount(r.matrix.malicious_merged),
                formatCount(r.matrix.honest_excluded),
                formatCount(r.matrix.honest_merged),
                rate(r.precision),
                rate(r.recall),
                rate(r.honest_fpr),
                formatDurationMs(r.wall_ms),
              ].map((v, i) => (
                <td key={i} className="px-2 py-1 text-right font-mono">
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
  if (rounds.length === 0) return <p className="text-sm text-ink-muted">No round has run yet.</p>;
  const first = rounds[0]?.round_index ?? 0;
  const lastIdx = rounds[rounds.length - 1]?.round_index ?? 0;
  const current = view ?? lastIdx;
  const sel = rounds.find((r) => r.round_index === current);
  return (
    <div className="space-y-4">
      <label className="flex flex-wrap items-center gap-3 text-sm">
        <span className="text-ink-muted">Viewing round</span>
        <input
          type="range"
          min={first}
          max={lastIdx}
          step={1}
          value={current}
          aria-label="Viewing round"
          aria-valuetext={`round ${String(current)} of ${String(lastIdx)}`}
          className="w-64 accent-[var(--ds-accent)]"
          onChange={(e) => {
            onView(Number(e.target.value));
          }}
        />
        <span className="font-mono" data-testid="viewing-round">
          {current}
        </span>
      </label>
      {sel && (
        <p className="text-sm text-ink-muted">
          {sel.added.length > 0 && `Joined: ${sel.added.join(", ")}. `}
          {sel.removed.length > 0 && `Left: ${sel.removed.join(", ")}. `}
          {sel.changed.length > 0 && `Changed: ${sel.changed.join(", ")}. `}
          {sel.added.length + sel.removed.length + sel.changed.length === 0 &&
            "No roster change in this round."}
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="border-collapse text-xs" aria-label="Verdicts per node and round">
          <thead>
            <tr>
              <th scope="col" className="px-2 py-1 text-left font-medium">
                Node
              </th>
              {rounds.map((r) => (
                <th
                  key={r.round_index}
                  scope="col"
                  className={cn(
                    "px-1 py-1 text-center font-mono font-medium",
                    r.round_index === current && "text-accent",
                  )}
                >
                  <button
                    type="button"
                    aria-label={`View round ${String(r.round_index)}`}
                    onClick={() => {
                      onView(r.round_index);
                    }}
                  >
                    {r.round_index}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {timeline.nodes.map((n) => (
              <tr key={n.node_id}>
                <th scope="row" className="px-2 py-0.5 text-left font-normal">
                  <span className="inline-flex items-center gap-1.5 font-mono">
                    <RoleRing kind={n.designated_role} size={12} />
                    {n.node_id}
                  </span>
                </th>
                {n.cells.map((c) => {
                  const v = c.verdict ? verdictInfo(c.verdict) : undefined;
                  // A baseline comparison arm runs no firewall: the node took part, unscreened.
                  const unscreened = !v && c.merged !== null;
                  return (
                    <td key={c.round_index} className="px-1 py-0.5">
                      <span
                        title={
                          v
                            ? `${n.node_id}, round ${String(c.round_index)}: ${v.label}${c.submitted_id && c.submitted_id !== n.node_id ? ` (as ${c.submitted_id})` : ""}`
                            : unscreened
                              ? `${n.node_id}, round ${String(c.round_index)}: merged without screening (no firewall)`
                              : `${n.node_id}, round ${String(c.round_index)}: not in this round`
                        }
                        className={cn(
                          "block h-3 w-5 rounded-[2px]",
                          !v && !unscreened && "border border-dashed border-border",
                          unscreened && "bg-border-strong",
                          c.round_index === current && "outline-1 outline-offset-1 outline-ink",
                        )}
                        style={v ? { background: `var(${VERDICTS[v.verdict].cssVar})` } : undefined}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
