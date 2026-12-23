/**
 * VerdictBadge: colour + icon + word for an engine verdict (lib/verdicts.ts). Never colour alone.
 * `quiet` is for dense tables: Allowed loses its ground and its word turns ink, so that the
 * verdicts that exclude a client stand out. `word={false}` leaves the icon alone where a word
 * does not fit; the word stays for screen readers, and the place needs a key that names the icons.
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
  word = true,
}: {
  verdict: string;
  size?: "sm" | "md";
  quiet?: boolean;
  word?: boolean;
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
      title={word ? info.help : `${info.label}. ${info.help}`}
      className={cn(
        "inline-flex items-center gap-1 rounded-sm align-middle font-medium whitespace-nowrap",
        plain ? "font-normal text-ink" : cn(info.text, info.bg),
        size === "sm" ? "h-5 text-xs" : "h-6 text-sm",
        word
          ? size === "sm"
            ? "px-1.5"
            : "px-2"
          : cn("justify-center", size === "sm" ? "w-5" : "w-6"),
      )}
    >
      <Icon aria-hidden className={cn(size === "sm" ? "size-3.5" : "size-4", plain && info.text)} />
      {word ? info.label : <span className="sr-only">{info.label}</span>}
    </span>
  );
}
