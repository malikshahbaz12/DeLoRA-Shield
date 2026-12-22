/**
 * VerdictBadge: colour + icon + word for an engine verdict (lib/verdicts.ts). Never colour alone.
 * `quiet` is for dense tables: Allowed loses its ground and its word turns ink, so that the
 * verdicts that exclude a client stand out.
 *
 *   <VerdictBadge verdict="QUARANTINE" />
 *   <VerdictBadge verdict={row.verdict} size="sm" quiet />
 */
import { cn } from "../../lib/cn";
import { verdictInfo } from "../../lib/verdicts";

export function VerdictBadge({
  verdict,
  size = "md",
  quiet = false,
}: {
  verdict: string;
  size?: "sm" | "md";
  quiet?: boolean;
}) {
  const info = verdictInfo(verdict);
  if (!info) {
    return (
      <span className="rounded-sm border border-border px-1.5 font-mono text-xs">{verdict}</span>
    );
  }
  const Icon = info.icon;
  const plain = quiet && info.verdict === "ALLOW";
  return (
    <span
      title={info.help}
      className={cn(
        "inline-flex items-center gap-1 rounded-sm align-middle font-medium whitespace-nowrap",
        plain ? "font-normal text-ink" : cn(info.text, info.bg),
        size === "sm" ? "h-5 px-1.5 text-xs" : "h-6 px-2 text-sm",
      )}
    >
      <Icon aria-hidden className={cn(size === "sm" ? "size-3.5" : "size-4", plain && info.text)} />
      {info.label}
    </span>
  );
}
