/**
 * Where a round's projection would be, when its update files are not on this computer. Results are
 * often copied without them: they are the large part, and everything else on the page is recorded.
 *
 *   errorView={(e) => (e.slug === "update-missing" ? <NoUpdateFiles /> : undefined)}
 */
import { Orbit } from "lucide-react";

import { EmptyState } from "../shared/EmptyState";

export function NoUpdateFiles() {
  return (
    <EmptyState
      icon={Orbit}
      message="This round's update files are not on this computer, so the clients cannot be placed. The scores and verdicts come from the recorded result."
    />
  );
}
