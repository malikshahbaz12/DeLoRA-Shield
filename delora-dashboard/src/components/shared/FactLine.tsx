/**
 * FactLine: a few facts side by side with hairlines between them, like the fields of the top bar.
 * For what is always true of the page's subject; a list of names and values is Facts.tsx.
 *
 * Every fact brings the hairline on its left. The list stands 13 px (hairline and space) further
 * left than its box, which cuts there: so no line of facts begins or ends with a hairline, and the
 * words keep to the edges of the page.
 *
 *   <FactLine label="Facts">{["20 clients", "Policy 0.3.0"]}</FactLine>
 */
import { Children, type ReactNode } from "react";

export function FactLine({ label, children }: { label: string; children: ReactNode }) {
  const items = Children.toArray(children);
  if (items.length === 0) return null;
  return (
    <div className="overflow-x-clip [overflow-clip-margin:4px]">
      <ul
        aria-label={label}
        className="-mr-3 -ml-[13px] flex flex-wrap gap-y-1 text-sm text-ink-muted tabular"
      >
        {items.map((item, i) => (
          <li key={i} className="border-l border-border-strong px-3 leading-4">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}
