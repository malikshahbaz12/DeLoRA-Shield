/**
 * CopyableHash: middle-truncated hash (first 8 … last 6) with a copy button. After a copy the
 * button shows a check for 1.5 s and a toast confirms it (I-26). The full value is in the title.
 *
 *   <CopyableHash value={c.evidence_hash} label="Evidence hash" />
 */
import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";

import { formatHash } from "../../lib/format";
import { toast } from "../../lib/toast";

const COPIED_MS = 1500;

export function CopyableHash({ value, label = "hash" }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => {
      setCopied(false);
    }, COPIED_MS);
    return () => {
      window.clearTimeout(timer);
    };
  }, [copied]);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      toast(`Copied ${label}.`, { tone: "success" });
    } catch {
      setCopied(false);
    }
  };
  return (
    <span className="inline-flex items-center gap-1">
      <code title={value} className="font-mono text-sm">
        {formatHash(value)}
      </code>
      <button
        type="button"
        onClick={() => void copy()}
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
