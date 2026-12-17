/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- the tooltip trigger must be reachable and open from the keyboard */
/**
 * ProvenanceTooltip: every number on screen says where it came from: the API endpoint and the
 * run artifact behind it (ADR-008). Wraps the value in a focusable element so keyboard users can
 * open it too.
 *
 *   <ProvenanceTooltip source={{ endpoint: "GET /rounds/round-000", artifact: "round_result.json" }}>
 *     <span>0.285</span>
 *   </ProvenanceTooltip>
 */
import type { ReactNode } from "react";

import { Tooltip } from "../../design/primitives/Tooltip";

export interface Provenance {
  /** The API call that returned the value, e.g. "GET /api/v1/system". */
  endpoint: string;
  /** The run artifact the API read, e.g. "runs/e2_detection/…/round_result.json". */
  artifact?: string;
  /** How the value was derived, if not shown verbatim. */
  note?: string;
}

export function ProvenanceTooltip({
  source,
  children,
}: {
  source: Provenance;
  children: ReactNode;
}) {
  return (
    <Tooltip
      content={
        <span className="block space-y-0.5">
          <span className="block font-medium">Source</span>
          <span className="block font-mono text-xs break-all">{source.endpoint}</span>
          {source.artifact !== undefined && (
            <span className="block font-mono text-xs break-all text-ink-muted">
              {source.artifact}
            </span>
          )}
          {source.note !== undefined && (
            <span className="block text-xs text-ink-muted">{source.note}</span>
          )}
        </span>
      }
    >
      <span
        tabIndex={0}
        className="cursor-help rounded-sm underline decoration-border decoration-dotted underline-offset-4"
      >
        {children}
      </span>
    </Tooltip>
  );
}
