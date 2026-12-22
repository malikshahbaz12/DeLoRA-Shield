/**
 * NotYetAvailable: the fourth panel state. Names the feature and the milestone that delivers it,
 * instead of an empty chart. The dashed mark is the same as a stage that has not been built.
 *
 *   <NotYetAvailable feature="settle" />
 */
import { CircleDashed } from "lucide-react";

import { MILESTONES, type Feature } from "../../lib/milestones";

export function NotYetAvailable({ feature, detail }: { feature: Feature; detail?: string }) {
  const m = MILESTONES[feature];
  return (
    <div className="flex items-start gap-3 py-5">
      <CircleDashed aria-hidden className="size-5 shrink-0 text-ink-muted" />
      <p className="text-base text-ink-muted">
        <span className="font-medium text-ink">{m.label}</span> arrives in {m.milestone}.
        {detail !== undefined && <span className="mt-1 block text-sm">{detail}</span>}
      </p>
    </div>
  );
}
