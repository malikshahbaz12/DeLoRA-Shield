/**
 * StatStrip and StatTile: the headline numbers of a page on one surface, divided by hairlines (not
 * a row of cards). Numbers are ink; a zero is grey; a verdict's colour stays on its mark. Every tile
 * has the same three lines (name, value, note), so the values stand on one line.
 *
 * The value is a string produced by lib/format.ts from an API response; "—" when unavailable. When
 * `onClick` is given the tile is a button (e.g. open /clients filtered by verdict).
 *
 *   <StatStrip label="Verdicts" footer={<VerdictBar counts={counts} />}>
 *     <StatTile label="Quarantined" value={formatCount(n)} source={prov} tone="quarantine" />
 *   </StatStrip>
 */
import { ArrowRight, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Skeleton } from "../../design/primitives/Skeleton";
import { cn } from "../../lib/cn";
import { ProvenanceTooltip, type Provenance } from "./ProvenanceTooltip";

export function StatStrip({
  children,
  footer,
  label,
  onDisplay = false,
}: {
  children: ReactNode;
  /** Runs under all tiles, e.g. a bar that shows how the round divides. */
  footer?: ReactNode;
  label?: string;
  /** The strip is part of a display: square, and its first name stands under the headline. */
  onDisplay?: boolean;
}) {
  return (
    <div
      {...(label !== undefined ? { role: "group", "aria-label": label } : {})}
      className={cn(
        "overflow-hidden bg-surface",
        onDisplay
          ? "border-t border-border [&_[data-tile]:first-child]:pl-6 max-lg:[&_[data-tile]]:pl-6"
          : "rounded-lg border border-border",
      )}
    >
      <div className="flex flex-wrap gap-px bg-border">{children}</div>
      {footer !== undefined && <div className="border-t border-border">{footer}</div>}
    </div>
  );
}

export type StatTone = "neutral" | "allow" | "quarantine" | "block" | "reject";
export interface StatStatus {
  kind: "pass" | "missed" | "not-measured" | "warning";
  text: string;
}

const TONE: Record<StatTone, string> = {
  neutral: "text-ink-muted",
  allow: "text-allow",
  quarantine: "text-quarantine",
  block: "text-block",
  reject: "text-reject",
};

export interface StatTileProps {
  label: string;
  value: string;
  unit?: string;
  source?: Provenance;
  /** The verdict or state the number belongs to; colours the mark, never the number. */
  tone?: StatTone;
  /** A verdict's or state's mark. Not for decoration. */
  icon?: LucideIcon;
  status?: StatStatus | undefined;
  /** Shown instead of a value when the feature is not built yet, e.g. "M5". */
  notAvailable?: string;
  footnote?: ReactNode;
  onClick?: () => void;
  /** For a tile that filters the page it is on: this is the filter in use. */
  pressed?: boolean;
  loading?: boolean;
}

/** Characters; no number of the console is as long. */
const LONG_VALUE = 14;

export function StatTile({
  label,
  value,
  unit,
  source,
  tone = "neutral",
  icon: Icon,
  status,
  notAvailable,
  footnote,
  onClick,
  pressed,
  loading = false,
}: StatTileProps) {
  const quiet = value === "0" || value === "—";
  const number = (
    // The key makes a changed value fade in, so a live number is seen to change. There is one line
    // for it: a name that is longer (an attack, a network) ends in an ellipsis.
    <span
      key={value}
      title={value.length > LONG_VALUE ? value : undefined}
      className={cn(
        "inline-block max-w-full animate-fade truncate align-top text-xl font-medium tracking-heading tabular",
        quiet ? "text-ink-subtle" : "text-ink",
      )}
    >
      {value}
      {unit !== undefined && unit !== "" && (
        <span className="ml-1 text-base font-normal text-ink-muted">{unit}</span>
      )}
    </span>
  );
  const body = (
    <>
      <span className="flex items-center gap-1.5 text-sm text-ink-muted">
        {Icon && <Icon aria-hidden className={cn("size-4", TONE[tone])} />}
        {label}
        {onClick && pressed === undefined && (
          <ArrowRight
            aria-hidden
            className="ml-auto size-4 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
          />
        )}
      </span>
      <span className="mt-1 block h-8">
        {loading ? (
          <span role="status" aria-label="Loading">
            <Skeleton className="h-6 w-16" />
          </span>
        ) : notAvailable !== undefined ? (
          <span className="text-md leading-8 text-ink-muted" title={`Arrives in ${notAvailable}`}>
            {notAvailable}
          </span>
        ) : source !== undefined && !onClick ? (
          <ProvenanceTooltip source={source} plain>
            {number}
          </ProvenanceTooltip>
        ) : (
          number
        )}
      </span>
      <span className="mt-0.5 block min-h-4 text-xs text-ink-muted">
        {status !== undefined && (
          <span
            className={cn(
              "block",
              (status.kind === "missed" || status.kind === "warning") &&
                "font-medium text-quarantine",
            )}
          >
            {status.text}
          </span>
        )}
        {footnote !== undefined && <span className="block">{footnote}</span>}
      </span>
    </>
  );
  const base = "group min-w-0 flex-1 basis-40 px-4 py-3 text-left";
  if (onClick) {
    return (
      <button
        type="button"
        data-tile
        onClick={onClick}
        {...(pressed === undefined ? {} : { "aria-pressed": pressed })}
        title={source ? `Source: ${source.artifact ?? source.endpoint}` : undefined}
        className={cn(
          base,
          // a button centres its content: beside a taller tile its name would drop off the line
          "flex flex-col justify-start transition-colors focus-visible:outline-offset-[-2px]",
          // one ground only: two background classes on one element compete in the stylesheet
          pressed === true
            ? "bg-accent-weak shadow-[inset_0_-2px_0_var(--ds-accent)]"
            : "bg-surface hover:bg-surface-sunken",
        )}
      >
        {body}
      </button>
    );
  }
  return (
    <div data-tile className={cn(base, "bg-surface")}>
      {body}
    </div>
  );
}
