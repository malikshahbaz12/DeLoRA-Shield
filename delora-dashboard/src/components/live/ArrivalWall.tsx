/**
 * ArrivalWall: the nodes of a live run. While a round is open, those that still have to send stand at
 * the left and those whose update has arrived at the right; a hairline divides them, because nobody
 * has judged anything yet. Once the round is judged the firewall's line stands there instead: merged
 * at the left, stopped at the right. A hollow mark is a node without an update, a solid one has sent.
 * No role is shown: nobody knows the role of a real node (ADR-006).
 */
import type { ReactNode } from "react";

import type { LiveNode } from "../../api/live";
import { LineSkeleton, Skeleton } from "../../design/primitives/Skeleton";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { VERDICTS, type Verdict } from "../../lib/verdicts";
import { NODE_STATE, nodeState } from "./liveText";

const STOPPED: readonly Verdict[] = ["QUARANTINE", "BLOCK", "REJECT"];

function Group({
  name,
  count,
  mark,
  children,
}: {
  name: string;
  count: number;
  mark?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-label={`${name}: ${String(count)}`}>
      <h3 className="mb-2 flex items-center gap-2 text-sm font-medium">
        {mark}
        {name}
        <span className="font-normal text-ink-muted">{formatCount(count)}</span>
      </h3>
      <ul className={PLACES}>{children}</ul>
    </section>
  );
}

function Node({ id, sent, note }: { id: string; sent: boolean; note: string }) {
  return (
    <li
      title={`${id}: ${note}`}
      className="flex h-11 min-w-0 items-center gap-2 rounded-sm border border-border-strong px-2.5"
    >
      <svg aria-hidden width="12" height="12" className="shrink-0">
        <circle
          cx={6}
          cy={6}
          r={4.5}
          strokeWidth={1.5}
          className={sent ? "fill-ink stroke-ink" : "fill-none stroke-ink-subtle"}
        />
      </svg>
      <span className="truncate font-mono text-xs">{id}</span>
      <span className="sr-only">{note}</span>
    </li>
  );
}

const WALL = "mt-4 grid grid-cols-1 border-t border-border px-6";
const PLACES = "grid grid-cols-[repeat(auto-fill,minmax(132px,1fr))] gap-2";

/** The wall of a run that is still being read, with a place for each of its nodes. */
export function WallSkeleton({ nodes }: { nodes: number }) {
  return (
    <div
      role="status"
      aria-label="Loading"
      className={cn(WALL, "md:grid-cols-[minmax(0,1fr)_1px_minmax(0,1fr)]")}
    >
      <div className="py-5 md:pr-6">
        <LineSkeleton className="mb-2" width="w-24" />
        <div className={PLACES}>
          {Array.from({ length: nodes }, (_, node) => (
            <Skeleton key={node} className="h-11" />
          ))}
        </div>
      </div>
      <div className="bg-border max-md:h-px" />
      <div className="py-5 md:pl-6">
        <LineSkeleton />
      </div>
    </div>
  );
}

export function ArrivalWall({
  nodes,
  verdicts,
  now,
}: {
  nodes: readonly LiveNode[];
  /** The verdicts of the round on view; null while its round is open. */
  verdicts: ReadonlyMap<string, Verdict> | null;
  now: number;
}) {
  const note = (n: LiveNode) => NODE_STATE[nodeState(n, now)];
  const here = nodes.filter((n) => !n.revoked);
  const to = here.filter((n) => !n.sent);
  const arrived = here.filter((n) => n.sent);
  const judged = [...(verdicts ?? [])];
  const merged = judged.filter(([, v]) => v === "ALLOW");
  const empty = (text: string) => <p className="text-sm text-ink-muted">{text}</p>;
  return (
    <div
      data-testid="arrival-wall"
      className={cn(
        WALL,
        verdicts === null
          ? "md:grid-cols-[minmax(0,1fr)_1px_minmax(0,1fr)]"
          : "md:grid-cols-[minmax(0,7fr)_2px_minmax(0,5fr)]",
      )}
    >
      <div className="py-5 md:pr-6">
        {verdicts === null ? (
          to.length === 0 ? (
            empty(
              here.length === 0 ? "Nodes stand here once they have a key." : "Nobody is missing.",
            )
          ) : (
            <Group name="Still to send" count={to.length}>
              {to.map((n) => (
                <Node key={n.node_id} id={n.node_id} sent={false} note={note(n)} />
              ))}
            </Group>
          )
        ) : merged.length === 0 ? (
          empty("No update was merged in this round.")
        ) : (
          <Group
            name="Allowed (merged)"
            count={merged.length}
            mark={<VERDICTS.ALLOW.icon aria-hidden className="size-4 text-allow" />}
          >
            {merged.map(([id]) => (
              <Node key={id} id={id} sent note="Allowed" />
            ))}
          </Group>
        )}
      </div>
      <div
        aria-hidden
        className={verdicts === null ? "bg-border max-md:h-px" : "bg-ink max-md:h-0.5"}
      />
      <div className="space-y-5 py-5 md:pl-6">
        {verdicts === null ? (
          arrived.length === 0 ? (
            empty("Updates that have arrived stand here. The firewall then judges them together.")
          ) : (
            <Group name="Arrived" count={arrived.length}>
              {arrived.map((n) => (
                <Node key={n.node_id} id={n.node_id} sent note={note(n)} />
              ))}
            </Group>
          )
        ) : merged.length === judged.length ? (
          empty("No update was stopped in this round.")
        ) : (
          STOPPED.map((v) => {
            const list = judged.filter(([, x]) => x === v);
            const { icon: Icon, label, text } = VERDICTS[v];
            return list.length === 0 ? null : (
              <Group
                key={v}
                name={label}
                count={list.length}
                mark={<Icon aria-hidden className={cn("size-4", text)} />}
              >
                {list.map(([id]) => (
                  <Node key={id} id={id} sent note={label} />
                ))}
              </Group>
            );
          })
        )}
      </div>
    </div>
  );
}
