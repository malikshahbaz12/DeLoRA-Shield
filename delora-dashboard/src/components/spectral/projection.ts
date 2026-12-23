/** Pure helpers for the cluster views (shared by the 3D canvas, the 2D scatter and tests). */
import type { Schemas } from "../../api/client";
import { formatRate } from "../../lib/format";
import { VERDICT_ORDER, type Verdict } from "../../lib/verdicts";

export type Projection = Schemas["Projection"];
export type ProjectionPoint = Projection["points"][number];
export type Evaluation = Schemas["RoundEvaluation"];

/** Points grouped by engine verdict: one InstancedMesh per group. */
export function instancesByVerdict(
  points: readonly ProjectionPoint[],
): Record<Verdict, ProjectionPoint[]> {
  const out = Object.fromEntries(VERDICT_ORDER.map((v) => [v, [] as ProjectionPoint[]])) as Record<
    Verdict,
    ProjectionPoint[]
  >;
  for (const p of points) out[p.verdict].push(p);
  return out;
}

/** The components and their shares of the variance: ["PC1", "13.6%"]. */
export function axisParts(projection: Projection): [string, string][] {
  const r = projection.explained_variance_ratio;
  return [0, 1, 2].map((i) => [`PC${String(i + 1)}`, formatRate(r[i])]);
}

/** "PC1 (13.6%)" from the projection's explained variance. */
export function axisLabels(projection: Projection): [string, string, string] {
  const r = projection.explained_variance_ratio;
  const lab = (i: number) => `PC${String(i + 1)} (${formatRate(r[i])})`;
  return [lab(0), lab(1), lab(2)];
}

/** Ground-truth attackers (simulation only, ADR-006): role other than "honest". */
export function attackerIds(evaluation: Evaluation | undefined): Set<string> {
  return new Set(
    (evaluation?.clients ?? []).filter((c) => c.role !== "honest").map((c) => c.client_id),
  );
}
