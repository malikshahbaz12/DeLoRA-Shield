/**
 * Network view (I-31): one tile per node, grouped by the firewall's verdict in the viewed round.
 * Each tile shows the node id, its designated role as a ring (solid = honest, dashed = malicious)
 * and a history strip (one cell per round so far, in the verdict's colour). The group's name and
 * mark carry the verdict; the tiles stay quiet. When a round lands, tiles move to their new group
 * in 150 ms (FLIP; none with reduced motion).
 */
import { useLayoutEffect, useRef } from "react";

import { cn } from "../../lib/cn";
import { prefersReducedMotion } from "../../lib/motion";
import { VERDICTS } from "../../lib/verdicts";
import { GROUP_ORDER, groupTiles, type GroupId, type Tile } from "./network";
import { ROLE_LABEL, RoleRing } from "./RoleRing";

/** The one long movement of the console: a node that crosses the wall. */
export const MOVE_MS = 420;

const STOPPED: readonly GroupId[] = ["QUARANTINE", "BLOCK", "REJECT"];

const GROUP_LABEL: Record<GroupId, string> = {
  ALLOW: "Allowed (merged)",
  QUARANTINE: VERDICTS.QUARANTINE.label,
  BLOCK: VERDICTS.BLOCK.label,
  REJECT: VERDICTS.REJECT.label,
  unscreened: "Merged without screening (no firewall)",
  absent: "Not in this round",
  waiting: "Waiting for the first round",
};

/** Positions are measured after every render; a tile that moved slides from its old place. */
function useFlip(layoutKey: string) {
  const nodes = useRef(new Map<string, HTMLElement>());
  const last = useRef(new Map<string, DOMRect>());
  useLayoutEffect(() => {
    const animate = !prefersReducedMotion();
    for (const [id, el] of nodes.current) {
      const now = el.getBoundingClientRect();
      const before = last.current.get(id);
      if (animate && before && (before.left !== now.left || before.top !== now.top)) {
        el.style.transition = "none";
        el.style.transform = `translate(${String(before.left - now.left)}px, ${String(before.top - now.top)}px)`;
        el.getBoundingClientRect(); // apply the start position before transitioning
        el.style.transition = `transform ${String(MOVE_MS)}ms cubic-bezier(0.2, 0, 0, 1)`;
        el.style.transform = "";
      }
      last.current.set(id, now);
    }
  }, [layoutKey]);
  return (id: string) => (el: HTMLElement | null) => {
    if (el) nodes.current.set(id, el);
    else nodes.current.delete(id);
  };
}

function TileView({
  tile,
  selected,
  onSelect,
  refFor,
}: {
  tile: Tile;
  selected: boolean;
  onSelect: (id: string) => void;
  refFor: (el: HTMLElement | null) => void;
}) {
  const v = tile.group in VERDICTS ? VERDICTS[tile.group as keyof typeof VERDICTS] : null;
  const label = [
    tile.nodeId,
    `designated role (you assigned): ${ROLE_LABEL[tile.role].toLowerCase()}`,
    v ? v.label : GROUP_LABEL[tile.group],
    tile.result?.attacking ? "attacking this round" : null,
    tile.result && tile.result.submitted_id !== tile.nodeId
      ? `submitted as ${tile.result.submitted_id}`
      : null,
  ]
    .filter(Boolean)
    .join(", ");
  return (
    <li ref={refFor} data-node={tile.nodeId} data-group={tile.group} className="list-none">
      <button
        type="button"
        aria-label={label}
        aria-pressed={selected}
        title={tile.nodeId}
        onClick={() => {
          onSelect(tile.nodeId);
        }}
        className={cn(
          "with-marks flex h-11 w-full flex-col justify-between rounded-sm border px-2 py-1.5 text-left transition-colors",
          selected
            ? "border-accent bg-accent-weak"
            : "border-border-strong bg-surface hover:bg-surface-sunken",
        )}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          <RoleRing kind={tile.role} size={12} />
          <span className="truncate font-mono text-xs">{tile.nodeId}</span>
        </span>
        <span className="flex h-1 w-full gap-px" aria-hidden data-testid="history">
          {tile.history.slice(-12).map((h) => (
            <span
              key={h.round}
              className={cn("h-full flex-1", h.verdict === null && "bg-border")}
              style={
                h.verdict === null
                  ? undefined
                  : {
                      background:
                        h.verdict === "ALLOW"
                          ? "var(--ds-ink-subtle)"
                          : `var(${VERDICTS[h.verdict].cssVar})`,
                    }
              }
            />
          ))}
        </span>
      </button>
    </li>
  );
}

/** How to read a tile. */
function Key() {
  return (
    <p className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-ink-muted">
      <span>Designated role (you assigned):</span>
      <RoleRing kind="honest" size={12} showLabel />
      <RoleRing kind="malicious" size={12} showLabel />
      <span className="inline-flex items-center gap-1.5">
        <span aria-hidden className="flex h-1 w-12 gap-px">
          <span className="flex-1 bg-border" />
          <span className="flex-1 bg-ink-subtle" />
          <span className="flex-1 bg-ink-subtle" />
        </span>
        One mark per round so far; a stopped one has the colour of its verdict
      </span>
    </p>
  );
}

export function NetworkView({
  tiles,
  firewall,
  ended = false,
  selectedId,
  onSelect,
}: {
  tiles: readonly Tile[];
  /** False for the baseline arm of a comparison: no firewall ran, so no wall is drawn. */
  firewall: boolean;
  /** The session is over: whoever has not taken part by now never will. */
  ended?: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const groups = groupTiles(tiles);
  const layoutKey = tiles.map((t) => `${t.nodeId}:${t.group}`).join("|");
  const refFor = useFlip(layoutKey);
  const stopped = STOPPED.reduce((n, g) => n + (groups.get(g)?.length ?? 0), 0);
  const section = (g: GroupId) => {
    const list = groups.get(g) ?? [];
    if (list.length === 0) return null;
    const v = g in VERDICTS ? VERDICTS[g as keyof typeof VERDICTS] : null;
    const Icon = v?.icon;
    const label = ended && g === "waiting" ? "Never took part" : GROUP_LABEL[g];
    return (
      <section key={g} aria-label={`${label}: ${String(list.length)}`} data-group-section={g}>
        <h3 className="mb-2 flex items-center gap-2 text-sm font-medium">
          {Icon && <Icon aria-hidden className={cn("size-4", v.text)} />}
          {label}
          <span className="font-normal text-ink-muted">{list.length}</span>
        </h3>
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(96px,1fr))] gap-2">
          {list.map((t) => (
            <TileView
              key={t.nodeId}
              tile={t}
              selected={t.nodeId === selectedId}
              onSelect={onSelect}
              refFor={refFor(t.nodeId)}
            />
          ))}
        </ul>
      </section>
    );
  };
  return (
    <div data-testid="network-view">
      <div
        className={cn(
          "grid grid-cols-1",
          firewall && "md:grid-cols-[minmax(0,7fr)_2px_minmax(0,5fr)]",
        )}
      >
        <div className={cn("space-y-5 py-5", firewall && "md:pr-6")}>
          {GROUP_ORDER.filter((g) => !STOPPED.includes(g)).map(section)}
        </div>
        {firewall && (
          <>
            {/* The firewall: the line of every chart, here as the wall between the two sides. */}
            <div aria-hidden data-testid="firewall-wall" className="h-0.5 bg-ink md:h-auto" />
            <div className="space-y-5 py-5 md:pl-6">
              {STOPPED.map(section)}
              {stopped === 0 && (
                <p className="text-sm text-ink-muted">
                  {tiles.some((t) => t.result !== null)
                    ? "No update was stopped in this round."
                    : ended
                      ? "The firewall had nothing to judge."
                      : "Updates that the firewall stops will stand here."}
                </p>
              )}
            </div>
          </>
        )}
      </div>
      <div className="border-t border-border py-3">
        <Key />
      </div>
    </div>
  );
}
