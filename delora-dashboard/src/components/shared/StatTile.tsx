/**
 * StatTile: one headline number with its label, unit, provenance and optional status.
 * The value is a string produced by lib/format.ts from an API response; "—" when unavailable.
 * When `onClick` is given the tile is a button (e.g. open /clients filtered by verdict).
 *
 *   <StatTile label="Quarantined" value={formatCount(n)} source={prov} tone="quarantine" />
 */
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { ProvenanceTooltip, type Provenance } from "./ProvenanceTooltip";

export type StatTone = "neutral" | "allow" | "quarantine" | "block" | "reject";
export interface StatStatus {
  kind: "pass" | "missed" | "not-measured" | "warning";
  text: string;
}

const TONE: Record<StatTone, string> = {
  neutral: "text-ink",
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
  tone?: StatTone;
  icon?: LucideIcon;
  status?: StatStatus | undefined;
  /** Shown instead of a value when the feature is not built yet, e.g. "M5". */
  notAvailable?: string;
  footnote?: ReactNode;
  onClick?: () => void;
  loading?: boolean;
}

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
  loading = false,
}: StatTileProps) {
  const number = (
    <span className={cn("font-mono text-xl font-medium tabular", TONE[tone])}>
      {value}
      {unit !== undefined && unit !== "" && (
        <span className="ml-1 text-base text-ink-muted">{unit}</span>
      )}
    </span>
  );
  const body = (
    <>
      <span className="flex items-center gap-1.5 text-sm text-ink-muted">
        {Icon && <Icon aria-hidden className={cn("size-3.5", TONE[tone])} />}
        {label}
      </span>
      <span className="mt-1 block min-h-8">
        {loading ? (
          <span role="status" className="text-sm text-ink-muted">
            Loading…
          </span>
        ) : notAvailable !== undefined ? (
          <span className="text-base text-ink-muted" title={`Arrives in ${notAvailable}`}>
            {notAvailable}
          </span>
        ) : source !== undefined && !onClick ? (
          <ProvenanceTooltip source={source}>{number}</ProvenanceTooltip>
        ) : (
          number
        )}
      </span>
      {status !== undefined && (
        <span
          className={cn(
            "mt-1 block text-xs font-medium",
            status.kind === "pass" && "text-allow",
            (status.kind === "missed" || status.kind === "warning") && "text-quarantine",
            status.kind === "not-measured" && "text-ink-muted",
          )}
        >
          {status.text}
        </span>
      )}
      {footnote !== undefined && (
        <span className="mt-1 block text-xs text-ink-muted">{footnote}</span>
      )}
    </>
  );
  const base = "block w-full rounded-md border border-border bg-surface px-4 py-3 text-left";
  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        title={source ? `Source: ${source.endpoint}` : undefined}
        className={cn(
          base,
          "hover:bg-surface-sunken",
          status?.kind === "warning" && "border-quarantine",
        )}
      >
        {body}
      </button>
    );
  }
  return <div className={cn(base, status?.kind === "warning" && "border-quarantine")}>{body}</div>;
}
