/**
 * NotYetAvailable: the fourth panel state. Names the feature and the milestone that delivers it,
 * instead of an empty chart.
 *
 *   <NotYetAvailable feature="temporal" />
 */
import { Hourglass } from "lucide-react";

import { MILESTONES, type Feature } from "../../lib/milestones";

export function NotYetAvailable({ feature, detail }: { feature: Feature; detail?: string }) {
  const m = MILESTONES[feature];
  return (
    <div className="flex items-start gap-2 py-4 text-base text-ink-muted">
      <Hourglass aria-hidden className="mt-0.5 size-4 shrink-0" />
      <p>
        <span className="font-medium text-ink">{m.label}</span> arrives in {m.milestone}.
        {detail !== undefined && <span className="block text-sm">{detail}</span>}
      </p>
    </div>
  );
}
