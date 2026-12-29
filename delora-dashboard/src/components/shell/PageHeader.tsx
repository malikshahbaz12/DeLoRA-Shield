/**
 * Page header, the one pattern for every page (I-25, docs/ui/POLISH_CHECKLIST.md):
 * breadcrumb (12 px ink-muted) · title (24 px 600) · what the page answers (14 px ink-muted) ·
 * actions on the right, and under them the facts of what is on screen (RoundFacts.tsx). The
 * breadcrumb starts at the console home and keeps the selected run in its link.
 *
 * With a scope (I-26) the breadcrumb continues into the selected run: Console / Clients /
 * experiment / round / client. Each crumb links to that level (dropping what is below it); the
 * last one is the current location.
 */
import type { ReactNode } from "react";
import { Link, useLocation, useSearchParams } from "react-router";

import { usePageTitle } from "../../app/usePageTitle";
import { useSelectionSearch } from "../../app/useRunSelection";

export interface Crumb {
  label: string;
  to?: string;
}

export type CrumbScope = "experiment" | "round";

/** The crumbs below the page title for the selected run, deepest last. */
export function scopeCrumbs(
  params: URLSearchParams,
  scope: CrumbScope | undefined,
): { label: string; search: string; mono: true }[] {
  if (scope === undefined) return [];
  const out: { label: string; search: string; mono: true }[] = [];
  const keep = new URLSearchParams();
  const levels =
    scope === "experiment" ? (["exp"] as const) : (["exp", "round", "client"] as const);
  for (const k of levels) {
    const v = params.get(k);
    if (v === null) break;
    keep.set(k, v);
    out.push({ label: v, search: `?${keep.toString()}`, mono: true });
  }
  return out;
}

export function PageHeader({
  title,
  kind,
  description,
  actions,
  trail = [],
  scope,
  facts,
}: {
  title: string;
  /** What the title names, when people chose it: "Session" for a session called "Late ring". */
  kind?: string;
  /** One line: what the page answers. */
  description?: ReactNode;
  actions?: ReactNode;
  /** Extra crumbs between the console home and this page, e.g. a parent page. */
  trail?: readonly Crumb[];
  /** Continue the breadcrumb into the selected experiment (and round, and open client). */
  scope?: CrumbScope;
  /** A FactLine about the run or the round on screen. */
  facts?: ReactNode;
}) {
  usePageTitle(kind === undefined || kind === title ? title : `${kind} ${title}`);
  const search = useSelectionSearch();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const context = scopeCrumbs(params, scope);
  const crumbs: Crumb[] = [{ label: "Console", to: "/" }, ...trail];
  return (
    <header>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <nav aria-label="Breadcrumb">
            <ol className="flex flex-wrap items-center gap-x-1 text-xs break-all text-ink-muted">
              {crumbs.map((c) => (
                <li key={c.label} className="flex items-center gap-1">
                  {c.to !== undefined ? (
                    <Link
                      to={{ pathname: c.to, search }}
                      className="text-ink-muted no-underline hover:text-ink hover:underline"
                    >
                      {c.label}
                    </Link>
                  ) : (
                    <span>{c.label}</span>
                  )}
                  <span aria-hidden>/</span>
                </li>
              ))}
              {context.length === 0 ? (
                <li aria-current="page">{title}</li>
              ) : (
                <>
                  <li className="flex items-center gap-1">
                    <Link
                      to={{ pathname, search }}
                      className="text-ink-muted no-underline hover:text-ink hover:underline"
                    >
                      {title}
                    </Link>
                    <span aria-hidden>/</span>
                  </li>
                  {context.map((c, i) =>
                    i === context.length - 1 ? (
                      <li key={c.label} aria-current="page" className="font-mono">
                        {c.label}
                      </li>
                    ) : (
                      <li key={c.label} className="flex items-center gap-1">
                        <Link
                          to={{ pathname, search: c.search }}
                          className="font-mono text-ink-muted no-underline hover:text-ink hover:underline"
                        >
                          {c.label}
                        </Link>
                        <span aria-hidden>/</span>
                      </li>
                    ),
                  )}
                </>
              )}
            </ol>
          </nav>
          <h1 id="page-title" className="text-xl font-semibold tracking-heading">
            {title}
          </h1>
        </div>
        {actions !== undefined && <div className="flex min-w-0 items-center gap-2">{actions}</div>}
      </div>
      {(description !== undefined || facts !== undefined) && (
        <div className="mt-1 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          {description !== undefined && (
            <p data-testid="page-answers" className="min-w-0 text-base text-ink-muted">
              {description}
            </p>
          )}
          {facts}
        </div>
      )}
    </header>
  );
}
