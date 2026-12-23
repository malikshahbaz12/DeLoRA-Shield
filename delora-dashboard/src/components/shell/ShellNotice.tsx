/**
 * A page of the console that has only a message: no such address, not for this role, or failed. It
 * keeps the page header like any page, says what to do, and leads back to the run on screen.
 * PageNotice.tsx is the same for a failure of the console itself, when there is no frame.
 */
import type { ReactNode } from "react";
import { Link } from "react-router";

import { useShellRun } from "../../app/useShellRun";
import { Mark } from "../../design/brand/Mark";
import { buttonClass } from "../../design/primitives/Button";
import { cn } from "../../lib/cn";
import { PageHeader } from "./PageHeader";

export function ShellNotice({
  title,
  description,
  alert = false,
  children,
  actions,
}: {
  title: string;
  description: ReactNode;
  /** Announced at once by a screen reader, for a failure. */
  alert?: boolean;
  children: ReactNode;
  /** Before the way back. */
  actions?: ReactNode;
}) {
  const { search } = useShellRun();
  return (
    <>
      <PageHeader title={title} description={description} />
      <div {...(alert ? { role: "alert" } : {})} className="flex items-start gap-5 py-4">
        <Mark height={40} className="text-ink-subtle" />
        <div className="flex max-w-xl min-w-0 flex-col items-start gap-4">
          <div className="space-y-2 text-base break-words">{children}</div>
          <div className="flex flex-wrap gap-2">
            {actions}
            <Link
              to={{ pathname: "/", search }}
              className={cn(buttonClass("secondary"), "no-underline hover:text-ink")}
            >
              Back to Overview
            </Link>
          </div>
        </div>
      </div>
    </>
  );
}
