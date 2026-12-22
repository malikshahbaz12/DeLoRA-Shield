/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- the tooltip trigger must be reachable and open from the keyboard */
/**
 * ProvenanceTooltip: every number on screen says where it came from: the run file and the API call
 * behind it, and for a round also its policy version and the hash of its manifest, so a number can
 * be traced to one exact run (ADR-008). Wraps the value in a focusable element so keyboard users
 * can open it too.
 *
 *   <ProvenanceTooltip source={{ endpoint: "GET /rounds/round-000", artifact: "round_result.json" }}>
 *     <span>0.285</span>
 *   </ProvenanceTooltip>
 */
import type { ReactNode } from "react";

import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { formatHash } from "../../lib/format";

export interface Provenance {
  /** The API call that returned the value, e.g. "GET /api/v1/system". */
  endpoint: string;
  /** The run artifact the API read, e.g. "runs/e2_detection/…/round_result.json". */
  artifact?: string;
  /** How the value was derived, if not shown verbatim. */
  note?: string;
  /** Version of the policy that produced it, for values of one round. */
  policy?: string;
  /** SHA-256 of the round's manifest, for values of one round. */
  manifest?: string;
}

/** The lines of a source, in reading order. Exported for tests. */
export function provenanceRows(source: Provenance): [string, string][] {
  const rows: [string, string | undefined][] = [
    ["File", source.artifact],
    ["Policy", source.policy],
    ["Manifest", source.manifest === undefined ? undefined : formatHash(source.manifest)],
    ["API call", source.endpoint],
  ];
  return rows.filter((r): r is [string, string] => r[1] !== undefined && r[1] !== "");
}

export function ProvenanceTooltip({
  source,
  children,
  plain = false,
}: {
  source: Provenance;
  children: ReactNode;
  /** Without the dotted underline, where the text already reads as a source. */
  plain?: boolean;
}) {
  return (
    <Tooltip
      content={
        <span className="block">
          <span className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
            {provenanceRows(source).map(([name, value]) => (
              <span key={name} className="contents">
                <span className="text-xs text-border-strong">{name}</span>
                <span className="font-mono text-xs break-all">{value}</span>
              </span>
            ))}
          </span>
          {source.note !== undefined && (
            <span className="mt-1 block text-xs text-border-strong">{source.note}</span>
          )}
        </span>
      }
    >
      <span
        tabIndex={0}
        className={cn(
          "cursor-help rounded-sm",
          plain
            ? "min-w-0"
            : "underline decoration-border-strong decoration-dotted underline-offset-4",
        )}
      >
        {children}
      </span>
    </Tooltip>
  );
}
