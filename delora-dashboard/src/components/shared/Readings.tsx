/**
 * Readings: a few values in one line, each under its name, divided by hairlines, as on the front of
 * an instrument. For numbers that are looked at together with something beside them; a page's
 * headline numbers are a StatStrip, a list of settings is Facts.
 *
 *   <Readings>
 *     <Reading name="State">Running</Reading>
 *     <Reading name="Last round" mono>206 ms</Reading>
 *   </Readings>
 */
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export function Readings({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={cn("flex flex-wrap text-sm", className)}>{children}</dl>;
}

export function Reading({
  name,
  mono = false,
  children,
}: {
  name: ReactNode;
  mono?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="border-l border-border px-4 py-1 first:border-l-0 first:pl-0">
      <dt className="text-xs whitespace-nowrap text-ink-muted">{name}</dt>
      <dd className={cn("mt-0.5 whitespace-nowrap", mono && "font-mono")}>{children}</dd>
    </div>
  );
}
