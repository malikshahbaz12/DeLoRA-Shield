/**
 * Panel: the one container for page content. Title, optional description and actions slot; a
 * 1 px border, no shadow. Panels are never nested: a nested Panel logs a warning in development.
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
          <header className="flex min-h-11 items-start justify-between gap-4 border-b border-border px-4 py-2">
            <div className="min-w-0">
              {title !== undefined && (
                <h2 id={headingId} className="text-md font-semibold">
                  {title}
                </h2>
              )}
              {description !== undefined && <p className="text-sm text-muted">{description}</p>}
            </div>
            {actions !== undefined && (
              <div className="flex shrink-0 items-center gap-2">{actions}</div>
            )}
          </header>
        )}
        <div className={cn("p-4", bodyClassName)}>{children}</div>
      </section>
    </InPanel.Provider>
  );
}
