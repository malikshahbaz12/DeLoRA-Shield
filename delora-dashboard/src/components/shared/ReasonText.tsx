/** A client's first reason in a few words, for tables; the raw code and its numbers on hover. */
import type { ClientRow } from "../../api/client";
import { reasonLabel } from "../../lib/reasons";

export function firstReason(client: ClientRow): string {
  return client.reasons[0] ?? client.stage0.rules[0] ?? "";
}

export function ReasonText({ reason }: { reason: string }) {
  if (reason === "") return <span className="text-ink-subtle">—</span>;
  return (
    <span title={reason} className="whitespace-nowrap">
      {reasonLabel(reason)}
    </span>
  );
}
