/**
 * FactLine: a few facts side by side with hairlines between them, like the fields of the top bar.
 * For what is always true of the page's subject; a list of names and values is Facts.tsx.
 *
 *   <FactLine label="Facts">{["20 clients", "Policy 0.3.0"]}</FactLine>
 */
import { Children, type ReactNode } from "react";

export function FactLine({ label, children }: { label: string; children: ReactNode }) {
  const items = Children.toArray(children);
  if (items.length === 0) return null;
  return (
    <ul
      aria-label={label}
      className="flex flex-wrap gap-y-1 text-sm text-ink-muted tabular [&>li]:border-r [&>li]:border-border-strong [&>li]:pr-3 [&>li]:pl-3 [&>li:first-child]:pl-0 [&>li:last-child]:border-r-0 [&>li:last-child]:pr-0"
    >
      {items.map((item, i) => (
        <li key={i} className="leading-4">
          {item}
        </li>
      ))}
    </ul>
  );
}
