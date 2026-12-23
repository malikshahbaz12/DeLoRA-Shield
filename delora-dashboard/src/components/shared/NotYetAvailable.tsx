/**
 * NotYetAvailable: the fourth panel state. Names the feature, what is true of it today and the
 * milestone it belongs to, instead of an empty chart. The dashed mark is the same as that of a
 * stage that does not run yet.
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
        <span className="font-medium text-ink">{m.label}</span>: {m.today.text} (milestone{" "}
        {m.milestone}).
        {detail !== undefined && <span className="mt-1 block text-sm">{detail}</span>}
      </p>
    </div>
  );
}
