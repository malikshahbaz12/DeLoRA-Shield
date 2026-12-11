/**
 * CopyableHash: middle-truncated hash (first 8 … last 6) with a copy button; "Copied" shows for
 * 1.5 s. The full value is in the title and copied to the clipboard.
 *
 *   <CopyableHash value={c.evidence_hash} label="Evidence hash" />
 */
import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";

import { formatHash } from "../../lib/format";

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
        className="inline-flex size-6 items-center justify-center rounded-sm text-muted hover:bg-surface-muted hover:text-text"
      >
        {copied ? (
          <Check aria-hidden className="size-3.5 text-allow" />
        ) : (
          <Copy aria-hidden className="size-3.5" />
        )}
      </button>
      <span aria-live="polite" className={copied ? "text-xs text-allow" : "sr-only"}>
        {copied ? "Copied" : ""}
      </span>
    </span>
  );
}
