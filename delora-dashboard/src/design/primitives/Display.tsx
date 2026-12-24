import { useId, type ReactNode } from "react";

import { cn } from "../../lib/cn";

export function Display({
  title,
  lede,
  actions,
  children,
  foot,
  className,
}: {
  title: ReactNode;
  lede?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  foot?: ReactNode;
  className?: string;
}) {
  const id = useId();
  return (
    <section
      data-display
      aria-labelledby={id}
      className={cn("overflow-hidden rounded-lg border border-border bg-surface", className)}
    >
      <header className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3 px-6 pt-5">
        <div className="min-w-0 flex-1 basis-96">
          <h2 id={id} className="text-xl font-semibold sm:text-2xl tracking-heading text-balance">
            {title}
          </h2>
          {lede !== undefined && (
            <p className="mt-1 max-w-[84ch] text-base text-ink-muted">{lede}</p>
          )}
        </div>
        {actions !== undefined && (
          <div className="flex min-h-10 max-w-full flex-wrap items-center gap-2">{actions}</div>
        )}
      </header>
      {children}
      {foot}
    </section>
  );
}
