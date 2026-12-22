/**
 * Facts: names and values, one per line with a hairline between them; the value stands at the
 * right. For a handful of settings or versions, where a table would be too much.
 *
 *   <Facts>
 *     <Fact name="API" mono>{versions.api}</Fact>
 *   </Facts>
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export function Facts({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={cn("divide-y divide-border text-sm", className)}>{children}</dl>;
}

export function Fact({
  name,
  mono = false,
  children,
  ...rest
}: {
  name: ReactNode;
  mono?: boolean;
  children: ReactNode;
  "data-testid"?: string;
}) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5" {...rest}>
      <dt className="shrink-0 text-ink-muted">{name}</dt>
      <dd className={cn("min-w-0 text-right break-words", mono && "font-mono")}>{children}</dd>
    </div>
  );
}
