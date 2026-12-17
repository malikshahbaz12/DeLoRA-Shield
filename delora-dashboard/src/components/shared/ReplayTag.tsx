/**
 * Tag for an imported run (ADR-018, P1-09): a completed run made on another machine (the lab PC
 * or Colab) and added with `delora-admin import-run`. Built like SimulatedTag (same neutral
 * outline, no colour of its own) so it is never read as a verdict, and never as a live run.
 *
 *   <ReplayTag />   -> "Replay"
 */
import { SimulatedTag } from "./SimulatedTag";

export function ReplayTag({ title, className }: { title?: string; className?: string }) {
  return (
    <SimulatedTag
      label="Replay"
      title={
        title ??
        "A completed run made on another machine and imported (delora-admin import-run); nothing here is live"
      }
      {...(className !== undefined ? { className } : {})}
    />
  );
}
