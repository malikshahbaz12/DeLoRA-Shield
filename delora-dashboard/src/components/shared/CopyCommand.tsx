/** A shell command in mono with a copy button (the icon turns to a check for 1.5 s; a toast confirms, I-26). */
import { Check, Copy } from "lucide-react";

import { useCopy } from "./useCopy";

export function CopyCommand({ command }: { command: string }) {
  const { copied, copy, ref } = useCopy<HTMLElement>();
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-sm border border-border bg-surface-sunken pl-2">
      <code ref={ref} className="min-w-0 py-1 font-mono text-sm break-words">
        {command}
      </code>
      <button
        type="button"
        aria-label={copied ? "Command copied" : `Copy command ${command}`}
        onClick={() => {
          copy(command, "Command copied.");
        }}
        className="inline-flex size-8 shrink-0 items-center justify-center rounded-sm text-ink-muted hover:text-ink"
      >
        {copied ? (
          <Check aria-hidden className="size-4 text-allow" />
        ) : (
          <Copy aria-hidden className="size-4" />
        )}
      </button>
    </span>
  );
}
