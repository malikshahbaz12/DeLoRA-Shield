/**
 * Panel: the one container for page content. Header: 16 px 600 title, optional description and
 * actions, set apart from the body by space; hairlines are kept for dividing data. Body padding
 * 16 px. A 1 px border, no shadow; pages leave 24 px between panels. Panels are never nested: a
 * nested Panel logs a warning in development.
 *
 *   <Panel title="Highest-risk clients" actions={<Button size="sm">View all</Button>}>…</Panel>
 */
import { createContext, useContext, useEffect, useId, type ReactNode } from "react";

import { cn } from "../../lib/cn";

const InPanel = createContext(false);

export interface PanelProps {
  title?: ReactNode;
  description?: ReactNode;
  /** Puts a short description on the title's line, where there is room for it. */
  descriptionBeside?: boolean;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string | undefined;
  /** Replaces the body's default 16 px padding (e.g. "p-0" for an edge-to-edge table). */
  bodyClassName?: string;
  /** Element id for the heading, if the page links to it. */
  id?: string;
}

export function Panel({
  title,
  description,
  descriptionBeside = false,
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
        className={cn("rounded-lg border border-border bg-surface", className)}
      >
        {hasHeader && (
          <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 pt-3 pb-1">
            <div
              className={cn(
                "flex min-h-8 min-w-0 flex-1 basis-36",
                // 4 px above the title, so that titles side by side stand on one line whether or
                // not there is a description under them.
                descriptionBeside ? "flex-wrap items-center gap-x-3" : "flex-col pt-1",
              )}
            >
              {title !== undefined && (
                <h2 id={headingId} className="text-md font-semibold">
                  {title}
                </h2>
              )}
              {description !== undefined && <p className="text-sm text-ink-muted">{description}</p>}
            </div>
            {actions !== undefined && (
              <div className="flex min-h-8 max-w-full items-center gap-2">{actions}</div>
            )}
          </header>
        )}
        <div className={bodyClassName ?? (hasHeader ? "px-4 pt-2 pb-4" : "p-4")}>{children}</div>
      </section>
    </InPanel.Provider>
  );
}
