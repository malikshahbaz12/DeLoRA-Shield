/**
 * Facts: names and values, one per line with a hairline between them; the value stands at the
 * right, on a phone under its name when both do not fit. For a handful of settings or versions,
 * where a table would be too much.
 *
 *   <Facts>
 *     <Fact name="API" mono>{versions.api}</Fact>
 *   </Facts>
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { Breakable } from "./Breakable";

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
    <div className="flex items-baseline justify-between gap-x-4 py-1.5 max-sm:flex-wrap" {...rest}>
      <dt className="shrink-0 text-ink-muted">{name}</dt>
      <dd className={cn("min-w-0 text-right break-words max-sm:text-left", mono && "font-mono")}>
        {typeof children === "string" ? <Breakable>{children}</Breakable> : children}
      </dd>
    </div>
  );
}
