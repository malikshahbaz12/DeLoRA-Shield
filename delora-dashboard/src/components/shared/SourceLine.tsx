/**
 * SourceLine: where the values of a panel come from (ADR-008), on one line: the run file, or the
 * API call when there is no file. The full source opens on hover and from the keyboard.
 *
 *   <SourceLine source={prov.round(exp, round)} />
 */
import { cn } from "../../lib/cn";
import { ProvenanceTooltip, type Provenance } from "./ProvenanceTooltip";

export function SourceLine({ source, className }: { source: Provenance; className?: string }) {
  return (
    <p className={cn("flex min-w-0 items-baseline gap-1.5 text-xs text-ink-muted", className)}>
      <span className="shrink-0">Source</span>
      <ProvenanceTooltip source={source} plain>
        <span className="block truncate font-mono">{source.artifact ?? source.endpoint}</span>
      </ProvenanceTooltip>
    </p>
  );
}
