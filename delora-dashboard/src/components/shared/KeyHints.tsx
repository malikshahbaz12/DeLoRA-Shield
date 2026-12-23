/**
 * Key caps, and the line under a keyboard-driven panel that says which keys work in it. The keys
 * are a hint for the eye; the shortcuts help (?) lists them for everyone.
 *
 *   <KeyCaps keys={["g", "o"]} />
 *   <KeyHints hints={[[["↑", "↓"], "move"], [["Enter"], "open"]]} />
 */
import { cn } from "../../lib/cn";

export function KeyCaps({ keys, className }: { keys: readonly string[]; className?: string }) {
  return (
    <span className={cn("flex shrink-0 gap-1", className)}>
      {keys.map((k) => (
        <kbd
          key={k}
          className="rounded-sm border border-border-strong bg-surface px-1 font-mono text-xs font-normal text-ink-muted"
        >
          {k}
        </kbd>
      ))}
    </span>
  );
}

export function KeyHints({
  hints,
  className,
}: {
  hints: readonly (readonly [keys: readonly string[], what: string])[];
  className?: string;
}) {
  return (
    <p
      aria-hidden
      className={cn(
        "flex shrink-0 items-center gap-4 border-t border-border px-4 py-2 text-xs text-ink-muted",
        className,
      )}
    >
      {hints.map(([keys, what]) => (
        <span key={what} className="flex items-center gap-1.5">
          <KeyCaps keys={keys} />
          {what}
        </span>
      ))}
    </p>
  );
}
