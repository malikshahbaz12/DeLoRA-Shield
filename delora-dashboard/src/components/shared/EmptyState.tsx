/**
 * EmptyState: nothing to show yet, and the exact command that produces it (copyable).
 *
 *   <EmptyState title="No runs yet" body="Run an experiment first." command="make e2" />
 */
import type { ReactNode } from "react";

import { CopyCommand } from "./CopyCommand";

export function EmptyState({
  title,
  body,
  command,
}: {
  title: string;
  body?: ReactNode;
  command?: string;
}) {
  return (
    <div className="flex flex-col items-start gap-2 py-6">
      <p className="text-md font-medium">{title}</p>
      {body !== undefined && <p className="text-base text-muted">{body}</p>}
      {command !== undefined && <CopyCommand command={command} />}
    </div>
  );
}
