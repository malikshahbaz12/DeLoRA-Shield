/**
 * PageNotice: a whole page that has nothing to show but a message: no such address, or a page
 * that failed. The mark, what happened, what to do next.
 */
import type { ReactNode } from "react";
import { Link } from "react-router";

import { usePageTitle } from "../../app/usePageTitle";
import { Mark } from "../../design/brand/Mark";
import { buttonClass } from "../../design/primitives/Button";

export function PageNotice({
  title,
  alert = false,
  children,
}: {
  title: string;
  /** Announced at once by a screen reader, for a failure. */
  alert?: boolean;
  children: ReactNode;
}) {
  usePageTitle(title);
  return (
    <section
      aria-labelledby="page-title"
      className="max-w-xl px-6 py-16 [main_&]:px-0"
      {...(alert ? { role: "alert" } : {})}
    >
      <Mark height={40} className="text-ink-subtle" />
      <h1 id="page-title" className="mt-6 text-xl font-semibold tracking-heading">
        {title}
      </h1>
      <div className="mt-2 space-y-2 text-base text-ink-muted">{children}</div>
      <Link to="/" className={`${buttonClass("secondary")} mt-6 no-underline hover:text-ink`}>
        Back to Overview
      </Link>
    </section>
  );
}
