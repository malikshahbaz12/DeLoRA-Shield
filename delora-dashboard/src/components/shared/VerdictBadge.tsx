/**
 * VerdictBadge: colour + icon + word for an engine verdict (lib/verdicts.ts). Never colour alone.
 *
 *   <VerdictBadge verdict="QUARANTINE" />
 */
import { cn } from "../../lib/cn";
import { verdictInfo } from "../../lib/verdicts";

export function VerdictBadge({ verdict, size = "md" }: { verdict: string; size?: "sm" | "md" }) {
  const info = verdictInfo(verdict);
  if (!info) {
    return (
      <span className="rounded-sm border border-border px-1.5 font-mono text-xs">{verdict}</span>
    );
  }
  const Icon = info.icon;
  return (
    <span
      title={info.help}
      className={cn(
        "inline-flex items-center gap-1 rounded-sm font-medium whitespace-nowrap",
        info.text,
        info.bg,
        size === "sm" ? "h-5 px-1.5 text-xs" : "h-6 px-2 text-sm",
      )}
    >
      <Icon aria-hidden className={size === "sm" ? "size-3" : "size-3.5"} />
      {info.label}
    </span>
  );
}
