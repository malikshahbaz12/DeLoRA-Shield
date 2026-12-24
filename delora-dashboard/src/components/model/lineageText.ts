/**
 * What a round did to the model, in words. The API says it as `merge`: "allowed" (the updates the
 * firewall let through), "unscreened" (every update, no firewall ran) or "none" (judged only).
 */
import type { Schemas } from "../../api/client";
import { formatCount, plural } from "../../lib/format";

export type Lineage = Schemas["RoundLineage"];
export type LineageStep = Schemas["LineageStep"];
export type LineageNode = Schemas["LineageNode"];

export function stepOf(l: Lineage): LineageStep | undefined {
  return l.steps.find((s) => s.round_id === l.round_id);
}

/** "8 of 12 merged", "judged only". */
export function mergedText(s: LineageStep): string {
  if (s.merge === "none") return "judged only";
  if (s.merged === null) return "merged, count not recorded";
  return `${formatCount(s.merged)} of ${formatCount(s.nodes)} merged`;
}

/** "5 of 20 nodes have trained", or without the total when the run has not said it yet. */
export function trainedText(l: Lineage): string {
  const n = l.nodes.length;
  if (l.expected != null)
    return `${formatCount(n)} of ${plural(l.expected, "node")} ${n === 1 ? "has" : "have"} trained`;
  return `${plural(n, "node")} ${n === 1 ? "has" : "have"} trained so far`;
}

export function madeSentence(l: Lineage): string {
  if (l.under_way)
    return `This round is under way: ${trainedText(l)}. The firewall judges the updates when all of them are in.`;
  const s = stepOf(l);
  if (s === undefined) return "This round is not recorded yet.";
  const generated =
    l.generator !== null ? " The updates were generated; no model was trained." : "";
  if (s.merge === "none")
    return `This round judged ${formatCount(s.nodes)} updates and merged none of them, so it made no new model.${generated}`;
  const n = formatCount(s.merged ?? s.nodes);
  const how =
    s.merge === "unscreened"
      ? `No firewall judged this round: all ${formatCount(s.nodes)} updates were merged, whatever they held.`
      : `The firewall let ${n} of ${formatCount(s.nodes)} updates into the new model.`;
  return `${how}${s.made === null ? " The merge was recorded, but its file was not saved." : ""}${generated}`;
}

/** What the display of a round's model says first. */
export function modelAnswer(l: Lineage): string {
  if (l.under_way) return trainedText(l);
  const s = stepOf(l);
  if (s === undefined) return "This round is not recorded yet";
  if (s.merge === "none") return "This round made no new model";
  const all = formatCount(s.nodes);
  if (s.merge === "unscreened") return `All ${all} updates were merged without a firewall`;
  if (s.merged === null) return "The firewall chose the updates of this model";
  return `${formatCount(s.merged)} of ${all} updates went into the new model`;
}

/** The sentence under it: what the headline and the drawing do not say. */
export function modelLede(l: Lineage): string {
  const s = stepOf(l);
  const says: string[] = [];
  if (l.under_way) says.push("The firewall judges the updates when all of them are in.");
  else if (s?.merge === "none")
    says.push(`The firewall judged ${plural(s.nodes, "update")} and merged none of them.`);
  else if (s?.merge === "unscreened") says.push("No firewall judged them, whatever they held.");
  else says.push("One strand per node; the firewall decides which ones run on.");
  if (s !== undefined && s.merge !== "none" && s.made === null && !l.under_way)
    says.push("The merge was recorded, but its file was not saved.");
  if (l.generator !== null) says.push("The updates were generated; no model was trained.");
  return says.join(" ");
}

/** Whether every round started from exactly what the round before it made; null when unknown. */
export function unbroken(steps: readonly LineageStep[]): boolean | null {
  const known = steps.slice(1).flatMap((s) => (s.continues === null ? [] : [s.continues]));
  return known.length === 0 ? null : known.every(Boolean);
}

/** Rounds with a file whose numbers are not those it was saved with. */
export function altered(steps: readonly LineageStep[]): string[] {
  return steps
    .filter((s) => s.started_from?.intact === false || s.made?.intact === false)
    .map((s) => s.round_id);
}

/** Where a node's update went, for the table and the drawer. */
export function inModel(merged: boolean | null): string {
  if (merged === null) return "Nothing merged";
  return merged ? "Yes" : "Left out";
}
