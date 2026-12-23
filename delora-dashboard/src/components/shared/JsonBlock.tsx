/**
 * JsonBlock: a recorded object as it is, folded away behind its name, with a copy button.
 *
 *   <JsonBlock title="Record as JSON" value={record} copyLabel="Copy record" testId="record-json" />
 */
import { ChevronRight } from "lucide-react";

import { Button } from "../../design/primitives/Button";
import { toast } from "../../lib/toast";

export function JsonBlock({
  title,
  value,
  copyLabel,
  testId,
}: {
  title: string;
  value: unknown;
  copyLabel: string;
  testId?: string;
}) {
  const text = JSON.stringify(value, null, 2);
  return (
    <details className="group/json">
      <summary className="-mx-1 flex h-8 cursor-pointer list-none items-center gap-1 rounded-sm px-1 text-base font-semibold hover:bg-surface-sunken [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden
          className="size-4 text-ink-muted transition-transform group-open/json:rotate-90 motion-reduce:transition-none"
        />
        {title}
      </summary>
      <div className="mt-2">
        <pre
          data-testid={testId}
          className="max-h-96 overflow-auto rounded-sm bg-surface-sunken p-3 font-mono text-xs"
        >
          {text}
        </pre>
        <Button
          size="sm"
          className="mt-2"
          onClick={() => {
            navigator.clipboard.writeText(text).then(
              () => toast("Copied as JSON.", { tone: "success" }),
              () => toast("Could not copy to the clipboard.", { tone: "error" }),
            );
          }}
        >
          {copyLabel}
        </Button>
      </div>
    </details>
  );
}
