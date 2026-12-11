/** A shell command in mono with a copy button ("Copied" for 1.5 s). */
import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";

export function CopyCommand({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => {
      setCopied(false);
    }, 1500);
    return () => {
      window.clearTimeout(timer);
    };
  }, [copied]);
  return (
    <span className="inline-flex items-center gap-1 rounded-sm border border-border bg-surface-muted pl-2">
      <code className="font-mono text-sm">{command}</code>
      <button
        type="button"
        aria-label={copied ? "Command copied" : `Copy command ${command}`}
        onClick={() => {
          navigator.clipboard.writeText(command).then(
            () => {
              setCopied(true);
            },
            () => {
              setCopied(false);
            },
          );
        }}
        className="inline-flex size-7 items-center justify-center rounded-sm text-muted hover:text-text"
      >
        {copied ? (
          <Check aria-hidden className="size-3.5 text-allow" />
        ) : (
          <Copy aria-hidden className="size-3.5" />
        )}
      </button>
      <span aria-live="polite" className={copied ? "pr-2 text-xs text-allow" : "sr-only"}>
        {copied ? "Copied" : ""}
      </span>
    </span>
  );
}
