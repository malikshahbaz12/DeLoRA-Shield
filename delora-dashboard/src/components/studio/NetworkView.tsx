/**
 * Network view (I-31): one 72 x 56 tile per node, grouped by the firewall's verdict in the viewed
 * round. Each tile shows the node id, its designated role as a ring (solid = honest, dashed =
 * malicious) and a history strip (one cell per round so far, in the verdict's colour). When a
 * round lands, tiles move to their new group in 150 ms (FLIP; none with reduced motion).
 */
import { useLayoutEffect, useRef } from "react";

import { cn } from "../../lib/cn";
import { VERDICTS } from "../../lib/verdicts";
import { GROUP_ORDER, groupTiles, type GroupId, type Tile } from "./network";
import { ROLE_LABEL, RoleRing } from "./RoleRing";

export const MOVE_MS = 150;

const GROUP_LABEL: Record<GroupId, string> = {
  ALLOW: "Allowed (merged)",
  QUARANTINE: VERDICTS.QUARANTINE.label,
  BLOCK: VERDICTS.BLOCK.label,
  REJECT: VERDICTS.REJECT.label,
  unscreened: "Merged without screening (no firewall)",
  absent: "Not in this round",
  waiting: "Waiting for the first round",
};

function reducedMotion(): boolean {
  return (
    (window as Partial<Window>).matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

/** Positions are measured after every render; a tile that moved slides from its old place. */
function useFlip(layoutKey: string) {
  const nodes = useRef(new Map<string, HTMLElement>());
  const last = useRef(new Map<string, DOMRect>());
  useLayoutEffect(() => {
    const animate = !reducedMotion();
    for (const [id, el] of nodes.current) {
      const now = el.getBoundingClientRect();
      const before = last.current.get(id);
      if (animate && before && (before.left !== now.left || before.top !== now.top)) {
        el.style.transition = "none";
        el.style.transform = `translate(${String(before.left - now.left)}px, ${String(before.top - now.top)}px)`;
        el.getBoundingClientRect(); // apply the start position before transitioning
        el.style.transition = `transform ${String(MOVE_MS)}ms ease-out`;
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
          "relative flex h-[56px] w-[72px] flex-col justify-between rounded-sm border bg-surface p-1 text-left",
          v ? v.border : "border-border",
          selected && "outline-2 outline-offset-2 outline-accent",
        )}
      >
        {/* The id gets the full width (ids like sybil-01 fit); the role ring sits below it. */}
        <span className="truncate font-mono text-[11px] leading-4">{tile.nodeId}</span>
        <RoleRing kind={tile.role} size={12} />
        <span className="flex h-1.5 w-full gap-px" aria-hidden data-testid="history">
          {tile.history.slice(-12).map((h) => (
            <span
              key={h.round}
              className={cn(
                "h-full flex-1 rounded-[1px]",
                h.verdict === null ? "bg-surface-sunken" : "",
              )}
              style={
                h.verdict === null
                  ? undefined
                  : { background: `var(${VERDICTS[h.verdict].cssVar})` }
              }
            />
          ))}
        </span>
      </button>
    </li>
  );
}

export function NetworkView({
  tiles,
  selectedId,
  onSelect,
}: {
  tiles: readonly Tile[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const groups = groupTiles(tiles);
  const layoutKey = tiles.map((t) => `${t.nodeId}:${t.group}`).join("|");
  const refFor = useFlip(layoutKey);
  return (
    <div className="space-y-4" data-testid="network-view">
      {GROUP_ORDER.map((g) => {
        const list = groups.get(g) ?? [];
        if (list.length === 0) return null;
        const v = g in VERDICTS ? VERDICTS[g as keyof typeof VERDICTS] : null;
        const Icon = v?.icon;
        return (
          <section
            key={g}
            aria-label={`${GROUP_LABEL[g]}: ${String(list.length)}`}
            data-group-section={g}
          >
            <h3 className="mb-2 flex items-center gap-2 text-sm font-medium">
              {Icon && <Icon aria-hidden className={cn("size-4", v.text)} />}
              {GROUP_LABEL[g]}
              <span className="font-mono text-ink-muted">{list.length}</span>
            </h3>
            <ul className="flex flex-wrap gap-2">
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
      })}
    </div>
  );
}
