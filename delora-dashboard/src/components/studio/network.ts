/**
 * Network view model (I-31): which group each node's tile sits in at a given round, and its
 * verdict history. Pure functions over the API's session, rounds and roster, so the view and
 * its tests share one definition.
 */
import type { Schemas } from "../../api/client";
import { VERDICT_ORDER, type Verdict } from "../../lib/verdicts";

type Session = Schemas["Session"];
type SessionRound = Schemas["SessionRound"];
type RoundNode = Schemas["RoundNode"];

/** "unscreened": took part in a baseline comparison arm (I-32), which runs no firewall. */
export type GroupId = Verdict | "unscreened" | "waiting" | "absent";

export const GROUP_ORDER: readonly GroupId[] = [
  ...VERDICT_ORDER,
  "unscreened",
  "absent",
  "waiting",
];

export interface Tile {
  nodeId: string;
  role: "honest" | "malicious";
  group: GroupId;
  /** This round's result, when the node took part. */
  result: RoundNode | null;
  /** Verdict per round up to the viewed round (null: not in that round). */
  history: { round: number; verdict: Verdict | null }[];
}

const isVerdict = (v: string | null): v is Verdict =>
  v !== null && (VERDICT_ORDER as readonly string[]).includes(v);

/**
 * Tiles at round `view` (a round index), or before any round when `view` is null: every node in
 * the live roster waits. Nodes that took part in the round sit in their verdict's group; roster
 * nodes that did not take part (not joined yet, or left) sit in "absent".
 */
export function tilesAt(
  session: Session,
  rounds: readonly SessionRound[],
  view: number | null,
): Tile[] {
  const upto = view === null ? [] : rounds.filter((r) => r.round_index <= view);
  const current = view === null ? undefined : rounds.find((r) => r.round_index === view);
  const roles = new Map<string, "honest" | "malicious">();
  for (const r of upto) for (const n of r.nodes) roles.set(n.node_id, n.designated_role);
  for (const n of session.nodes) if (!roles.has(n.node_id)) roles.set(n.node_id, n.designated_role);
  // Nodes shown: the viewed round's participants, then the live roster; a node that left the
  // roster and was not in the viewed round is not shown.
  const ids: string[] = [];
  const seen = new Set<string>();
  const push = (id: string) => {
    if (!seen.has(id)) {
      seen.add(id);
      ids.push(id);
    }
  };
  current?.nodes.forEach((n) => {
    push(n.node_id);
  });
  session.nodes.forEach((n) => {
    push(n.node_id);
  });
  return ids.map((id) => {
    const result = current?.nodes.find((n) => n.node_id === id) ?? null;
    const group: GroupId =
      view === null || current === undefined
        ? "waiting"
        : result === null
          ? "absent"
          : isVerdict(result.verdict)
            ? result.verdict
            : "unscreened";
    return {
      nodeId: id,
      role: roles.get(id) ?? "honest",
      group,
      result,
      history: upto.map((r) => {
        const v = r.nodes.find((n) => n.node_id === id)?.verdict ?? null;
        return { round: r.round_index, verdict: v !== null && isVerdict(v) ? v : null };
      }),
    };
  });
}

export function groupTiles(tiles: readonly Tile[]): Map<GroupId, Tile[]> {
  const out = new Map<GroupId, Tile[]>();
  for (const g of GROUP_ORDER) out.set(g, []);
  for (const t of tiles) out.get(t.group)?.push(t);
  for (const list of out.values()) list.sort((a, b) => a.nodeId.localeCompare(b.nodeId));
  return out;
}
