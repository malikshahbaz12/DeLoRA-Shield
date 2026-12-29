/**
 * CopyableHash: middle-truncated hash (first 8 … last 6) with a copy button. After a copy the
 * button shows a check for 1.5 s and a toast confirms it (I-26). The full value is in the title,
 * and on the page when the browser lets nothing be copied.
 *
 *   <CopyableHash value={c.evidence_hash} label="Evidence hash" />
 */
import { Check, Copy } from "lucide-react";

import { cn } from "../../lib/cn";
import { formatHash } from "../../lib/format";
import { useCopy } from "./useCopy";

export function CopyableHash({ value, label = "hash" }: { value: string; label?: string }) {
  const { copied, failed, copy, ref } = useCopy<HTMLElement>();
  return (
    <span className="inline-flex items-center gap-1">
      <code ref={ref} title={value} className={cn("font-mono text-sm", failed && "break-all")}>
        {failed ? value : formatHash(value)}
      </code>
      <button
        type="button"
        onClick={() => {
          copy(value, `Copied ${label}.`);
        }}
        aria-label={copied ? `${label} copied` : `Copy ${label}`}
        className="-my-1 inline-flex size-8 items-center justify-center rounded-sm text-ink-muted hover:bg-surface-sunken hover:text-ink"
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
