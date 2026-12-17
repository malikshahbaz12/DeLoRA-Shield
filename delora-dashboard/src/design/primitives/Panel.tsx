/**
 * Panel: the one container for page content. Header: 16 px 600 title, optional description and
 * actions, 1 px bottom border. Body padding 16 px. A 1 px border, no shadow; pages leave 24 px
 * between panels. Panels are never nested: a nested Panel logs a warning in development.
 *
 *   <Panel title="Highest-risk clients" actions={<Button size="sm">View all</Button>}>…</Panel>
 */
import { createContext, useContext, useEffect, useId, type ReactNode } from "react";

import { cn } from "../../lib/cn";

const InPanel = createContext(false);

export interface PanelProps {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  /** Replaces the body's default 16 px padding (e.g. "p-0" for an edge-to-edge table). */
  bodyClassName?: string;
  /** Element id for the heading, if the page links to it. */
  id?: string;
}

export function Panel({
  title,
  description,
  actions,
  children,
  className,
  bodyClassName,
  id,
}: PanelProps) {
  const nested = useContext(InPanel);
  const generated = useId();
  const headingId = id ?? `panel-${generated}`;
  useEffect(() => {
    if (nested && import.meta.env.DEV) {
      console.warn(
        "Panel is nested inside another Panel; nested cards are not allowed (INTERFACE MASTER).",
      );
    }
  }, [nested]);
  const hasHeader = title !== undefined || actions !== undefined;
  return (
    <InPanel.Provider value>
      <section
        aria-labelledby={title !== undefined ? headingId : undefined}
        className={cn("rounded-md border border-border bg-surface", className)}
      >
        {hasHeader && (
          <header className="flex min-h-12 items-center justify-between gap-4 border-b border-border px-4 py-3">
            <div className="min-w-0">
              {title !== undefined && (
                <h2 id={headingId} className="text-md font-semibold">
                  {title}
                </h2>
              )}
              {description !== undefined && <p className="text-sm text-ink-muted">{description}</p>}
            </div>
            {actions !== undefined && (
              <div className="flex shrink-0 items-center gap-2">{actions}</div>
            )}
          </header>
        )}
        <div className={bodyClassName ?? "p-4"}>{children}</div>
      </section>
    </InPanel.Provider>
  );
}
