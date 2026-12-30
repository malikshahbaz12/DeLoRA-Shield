/**
 * EmptyState (I-25): what is missing in one sentence, and at most one action: either the exact
 * command that produces the data (copyable) or a button. A small mark at the left; no pictures.
 *
 *   <EmptyState message="No runs yet; run the demo and its rounds appear here." command="make demo" />
 *   <EmptyState icon={SearchX} message="No clients match these filters." action={<Button>Clear filters</Button>} />
 */
import { Inbox, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { CopyCommand } from "./CopyCommand";

/** Give `command` or `action`, not both: an empty state has at most one action. */
export function EmptyState({
  icon: Icon = Inbox,
  message,
  command,
  action,
}: {
  icon?: LucideIcon;
  message: string;
  command?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-start gap-3 py-5">
      <Icon aria-hidden className="size-5 shrink-0 text-ink-muted" />
      <div className="flex min-w-0 flex-col items-start gap-3">
        {/* A name in it can be as long as the address of the page. */}
        <p className="max-w-full text-base break-words text-ink">{message}</p>
        {command !== undefined && <CopyCommand command={command} />}
        {action}
      </div>
    </div>
  );
}
